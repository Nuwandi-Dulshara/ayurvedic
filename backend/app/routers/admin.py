import csv
from collections import Counter
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from app.core.config import settings
from app.core.files import uploads
from app.core.helpers import audit, entries, found, number, page, reference, search_matches, stamp, write_lock
from app.database import db_session
from app.models import Appointment, Audit, Consultation, Dataset, Disease, DiseaseSymptom, Doctor, Enquiry, Knowledge, Model, ModelMetric, Prediction, Specialty, Symptom, TrainingJob, User, UserSession, Verification
from app.routers.consultations import consultation_view
from app.routers.verification import summary
from app.schemas.common import Input, Long, Short
from app.security.session import admin, doctor_for

router = APIRouter(prefix="/admin", dependencies=[Depends(admin)])


class Reason(Input):
    reason: Long


class CatalogInput(Input):
    name: Short
    description: str = ""
    symptoms: str = ""
    associatedDiseases: str = ""
    clinicalReviewStatus: str = ""


class Status(Input):
    status: Short


def count_by_month(rows):
    return [{"label": name, "value": value} for name, value in sorted(Counter(row.created_at.strftime("%Y-%m") for row in rows).items())]


@router.get("/dashboard")
def dashboard(db=Depends(db_session)):
    patients = entries(db, User, User.role == "patient")
    doctors = entries(db, Doctor)
    consultations = entries(db, Consultation)
    predictions = entries(db, Prediction)
    statuses = Counter(record.verification_status for record in doctors)
    active = sum(row.verification_status == "approved" and db.get(User, row.user_id).status == "active" for row in doctors)
    return {"summary": {"totalPatients": len(patients), "totalDoctors": len(doctors), "verifiedDoctors": active,
                        "pendingVerifications": statuses["pending"], "totalPredictions": len(predictions),
                        "totalConsultations": len(consultations), "totalAppointments": len(entries(db, Appointment)),
                        "activeModelStatus": "Unavailable"},
            "charts": {"patientRegistrations": count_by_month(patients), "doctorRegistrations": count_by_month(doctors),
                       "consultations": count_by_month(consultations), "predictions": count_by_month(predictions),
                       "verificationStatus": [{"label": name, "value": value} for name, value in sorted(statuses.items())]}}


def account_view(db, user):
    output = {"id": user.username, "fullName": user.full_name, "email": user.email,
              "registeredAt": stamp(user.created_at), "accountStatus": user.status,
              "permissions": ["suspend"] if user.status == "active" else ["restore"]}
    if user.role == "doctor":
        output = {**summary(db, doctor_for(db, user)), **output}
    else:
        from app.routers.patients import profile_row
        output["mobile"] = profile_row(db, user).details.get("mobile")
    return output


def account(db, role, identifier):
    return found(db.scalar(select(User).where(User.role == role, User.id == number(identifier, {"patient": "P", "doctor": "D"}[role]))))


def account_list(request, db, role):
    query = request.query_params
    return page(request, [row for user in entries(db, User, User.role == role) for row in [account_view(db, user)]
                          if search_matches(query.get("search", ""), row["id"], row["fullName"], row["email"])
                          and search_matches(query.get("district", ""), row.get("district"))
                          and search_matches(query.get("verificationStatus", "").replace(" ", "_"), row.get("verificationStatus"))])


@router.get("/patients")
def patients(request: Request, db=Depends(db_session)):
    return account_list(request, db, "patient")


@router.get("/doctors")
def doctors(request: Request, db=Depends(db_session)):
    return account_list(request, db, "doctor")


@router.get("/patients/{identifier}")
def patient_detail(identifier: str, db=Depends(db_session)):
    return account_view(db, account(db, "patient", identifier))


@router.get("/doctors/{identifier}")
def doctor_detail(identifier: str, db=Depends(db_session)):
    return account_view(db, account(db, "doctor", identifier))


@router.post("/patients/{identifier}/actions/{action}")
@router.post("/patients/{identifier}/{action}")
@router.post("/doctors/{identifier}/actions/{action}")
@router.post("/doctors/{identifier}/{action}")
def change_account(identifier: str, action: str, values: Reason, request: Request, actor=Depends(admin), db=Depends(db_session)):
    if action not in {"suspend", "restore"}:
        raise HTTPException(404, "Action not found.")
    write_lock(db)
    role = "patient" if "/patients/" in request.url.path else "doctor"
    user = account(db, role, identifier)
    expected = "active" if action == "suspend" else "suspended"
    if user.status != expected:
        raise HTTPException(409, "The account is already in this state.")
    user.status = "suspended" if action == "suspend" else "active"
    if action == "suspend":
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    audit(db, actor, "account_" + action, user.username)
    db.commit()
    return account_view(db, user)


catalog = {"specializations": Specialty, "diseases": Disease, "symptoms": Symptom}


def catalog_view(db, row):
    result = {"id": row.id, "name": row.name, "description": row.description, "status": row.status,
              "permissions": ["edit", "archive"] if row.status == "active" else ["restore"]}
    if isinstance(row, Disease):
        knowledge = db.scalar(select(Knowledge).where(Knowledge.disease_id == row.id).order_by(Knowledge.id.desc()).limit(1))
        result["clinicalReviewStatus"] = knowledge.review_status if knowledge else "draft"
        result["symptoms"] = ", ".join(db.get(Symptom, link.symptom_id).name for link in entries(db, DiseaseSymptom, DiseaseSymptom.disease_id == row.id))
    elif isinstance(row, Symptom):
        result["associatedDiseases"] = ", ".join(db.get(Disease, link.disease_id).name for link in entries(db, DiseaseSymptom, DiseaseSymptom.symptom_id == row.id))
    return result


def update_links(db, relation, row_id, text):
    own, target, model = ("disease_id", "symptom_id", Symptom) if relation == "symptoms" else ("symptom_id", "disease_id", Disease)
    if not text:
        return
    names = {part.strip() for part in text.split(",") if part.strip()}
    rows = list(db.scalars(select(model).where(model.name.in_(names), model.status == "active")))
    if len(rows) != len(names):
        raise HTTPException(422, "Every association must reference an existing active record.")
    db.execute(delete(DiseaseSymptom).where(getattr(DiseaseSymptom, own) == row_id))
    for related in rows:
        db.add(DiseaseSymptom(**{own: row_id, target: related.id}))


def resource_from_path(request):
    group = request.url.path.split("/")[4]
    return catalog[group]


@router.get("/specializations")
@router.get("/diseases")
@router.get("/symptoms")
def list_catalog(request: Request, db=Depends(db_session)):
    return page(request, [catalog_view(db, row) for row in entries(db, resource_from_path(request))
                if search_matches(request.query_params.get("search", ""), row.name, row.description)
                and search_matches(request.query_params.get("status", ""), row.status)])


@router.get("/specializations/{identifier}")
@router.get("/diseases/{identifier}")
@router.get("/symptoms/{identifier}")
def detail_catalog(identifier: str, request: Request, db=Depends(db_session)):
    return catalog_view(db, found(db.get(resource_from_path(request), number(identifier))))


def save_catalog(db, user, model, values, identifier=None):
    if values.clinicalReviewStatus.lower() in {"approved", "reviewed"}:
        raise HTTPException(403, "An authorized clinician must approve clinical knowledge.")
    row = found(db.get(model, number(identifier))) if identifier else model()
    row.name, row.description = values.name, values.description
    db.add(row)
    db.flush()
    if model is Disease:
        update_links(db, "symptoms", row.id, values.symptoms)
        if values.clinicalReviewStatus.lower() == "pending":
            db.add(Knowledge(disease_id=row.id, review_status="pending", content={"description": values.description}))
    if model is Symptom:
        update_links(db, "diseases", row.id, values.associatedDiseases)
    audit(db, user, "catalog_saved", model.__tablename__ + "/" + str(row.id))
    db.commit()
    return catalog_view(db, row)


@router.post("/specializations", status_code=201)
@router.post("/diseases", status_code=201)
@router.post("/symptoms", status_code=201)
def create_catalog(values: CatalogInput, request: Request, user=Depends(admin), db=Depends(db_session)):
    return save_catalog(db, user, resource_from_path(request), values)


@router.patch("/specializations/{identifier}")
@router.patch("/diseases/{identifier}")
@router.patch("/symptoms/{identifier}")
def edit_catalog(identifier: str, values: CatalogInput, request: Request, user=Depends(admin), db=Depends(db_session)):
    return save_catalog(db, user, resource_from_path(request), values, identifier)


@router.post("/specializations/{identifier}/actions/archive")
@router.post("/diseases/{identifier}/actions/archive")
@router.post("/symptoms/{identifier}/actions/archive")
def archive_catalog(identifier: str, values: Reason, request: Request, user=Depends(admin), db=Depends(db_session)):
    model = resource_from_path(request)
    row = found(db.get(model, number(identifier)))
    row.status = "archived"
    audit(db, user, "catalog_archived", model.__tablename__ + "/" + identifier)
    db.commit()
    return catalog_view(db, row)


@router.post("/specializations/{identifier}/actions/restore")
@router.post("/diseases/{identifier}/actions/restore")
@router.post("/symptoms/{identifier}/actions/restore")
def restore_catalog(identifier: str, values: Reason, request: Request, user=Depends(admin), db=Depends(db_session)):
    model = resource_from_path(request)
    row = found(db.get(model, number(identifier)))
    row.status = "active"
    audit(db, user, "catalog_restored", model.__tablename__ + "/" + identifier)
    db.commit()
    return catalog_view(db, row)


def dataset_record(db, identifier):
    return found(db.get(Dataset, number(identifier, "DS")))


def dataset_view(row):
    return {"id": reference("DS", row.id), "name": row.name, "version": row.version, "uploadedAt": stamp(row.created_at),
            "validationStatus": row.validation_status, "clinicalReviewStatus": row.review_status,
            "permissions": ["validate"], **row.report}


@router.get("/datasets")
def datasets(request: Request, db=Depends(db_session)):
    return page(request, [dataset_view(row) for row in entries(db, Dataset) if search_matches(
                request.query_params.get("search", ""), row.name, row.version)])


@router.get("/datasets/{identifier}")
def dataset(identifier: str, db=Depends(db_session)):
    row = dataset_record(db, identifier)
    versions = entries(db, Dataset, Dataset.name == row.name)
    return {**dataset_view(row), "versions": [{"id": item.id, "version": item.version, "date": stamp(item.created_at),
                                               "status": item.validation_status} for item in versions]}


def save_dataset(db, user, form):
    name = form.get("name", "").strip()
    if not name or len(name) > 160:
        raise HTTPException(422, "Enter a dataset name up to 160 characters.")
    with uploads() as store:
        file = store(form.get("file"), ("text/csv",))
        row = Dataset(name=name, version=file["key"][:12], file=file)
        db.add(row)
        db.flush()
        audit(db, user, "dataset_uploaded", reference("DS", row.id))
        db.commit()
    return dataset_view(row)


@router.post("/datasets", status_code=201)
async def upload_dataset(request: Request, user=Depends(admin), db=Depends(db_session)):
    async with request.form(max_files=1, max_fields=4) as form:
        return await run_in_threadpool(save_dataset, db, user, form)


def inspect_dataset(source):
    reader = csv.reader(StringIO(source), strict=True)
    headers = [value.strip() for value in next(reader)]
    schema = [name.casefold() for name in headers]
    required = {"disease", "symptoms"}
    errors = []
    if not required <= set(schema) or len(schema) != len(set(schema)):
        errors.append("Expected unique column headers including Disease and Symptoms.")
    allowed = required | {"common disease group", "disease group", "dosha types"}
    if set(schema) - allowed:
        errors.append("Unexpected columns. Upload only the approved research schema.")
    missing = Counter()
    duplicates = 0
    invalid_labels = 0
    cases, symptom_counts = Counter(), Counter()
    records, unique = [], set()
    for fields in reader:
        if len(fields) != len(headers):
            if "Rows have an inconsistent field count." not in errors:
                errors.append("Rows have an inconsistent field count.")
            continue
        fields = [value.strip() for value in fields]
        key = tuple(fields)
        duplicates += key in unique
        unique.add(key)
        records.append(fields)
        missing.update(name for name, value in zip(headers, fields) if not value)
        if required <= set(schema):
            disease, symptoms = (fields[schema.index(key)] for key in ("disease", "symptoms"))
            invalid_labels += not disease
            if disease:
                cases[disease.casefold()] += 1
            symptom_counts.update({item.strip().casefold() for item in symptoms.replace(";", ",").split(",") if item.strip()})
    if not records or invalid_labels or any(missing[name] for name in headers if name.casefold() == "symptoms"):
        errors.append("The dataset has missing required values or no records.")
    return {"recordCount": len(records), "columnCount": len(headers), "duplicates": duplicates,
            "missingValues": sum(missing.values()), "invalidLabels": invalid_labels,
            "columns": [{"name": name, "type": "text", "missing": missing[name]} for name in headers],
            "diseaseDistribution": dict(cases), "symptomDistribution": dict(symptom_counts.most_common(50)),
            "minimumRowsPerDisease": min(cases.values(), default=0),
            "validationSummary": "; ".join(errors) if errors else "CSV schema checks passed. Independence and clinical review are required.",
            "preview": {"columns": headers, "rows": [dict(zip(headers, fields)) for fields in records[:5]]} if not errors else {},
            "valid": not errors}


@router.post("/datasets/{identifier}/actions/validate")
@router.post("/datasets/{identifier}/validate")
def validate_dataset(identifier: str, user=Depends(admin), db=Depends(db_session)):
    row = dataset_record(db, identifier)
    try:
        body = (settings.storage.resolve() / row.file["key"]).read_text(encoding="utf-8-sig")
        row.report = inspect_dataset(body)
    except (OSError, UnicodeError, csv.Error, StopIteration):
        row.report = {"valid": False, "validationSummary": "The UTF-8 CSV could not be parsed."}
    row.validation_status = "validated" if row.report["valid"] else "invalid"
    audit(db, user, "dataset_validated", identifier)
    db.commit()
    return dataset_view(row)


def model_view(db, row):
    dataset = db.get(Dataset, row.dataset_id)
    return {"id": reference("ML", row.id), "name": row.name, "version": row.version, "datasetVersion": dataset.version,
            "evaluationStatus": row.evaluation_status, "deploymentStatus": "unavailable", "active": False, "permissions": []}


@router.get("/models")
def models(request: Request, db=Depends(db_session)):
    return page(request, [model_view(db, row) for row in entries(db, Model)])


@router.get("/models/{identifier}")
def model(identifier: str, db=Depends(db_session)):
    row = found(db.get(Model, number(identifier, "ML")))
    return {**model_view(db, row), "metadata": row.metadata_json, "trainingLogs": []}


@router.get("/models/{identifier}/metrics")
def model_metrics(identifier: str, db=Depends(db_session)):
    metric = found(db.scalar(select(ModelMetric).where(ModelMetric.model_id == number(identifier, "ML"))))
    return metric.metrics


@router.get("/model-performance")
def performance(db=Depends(db_session)):
    data = [{**model_view(db, db.get(Model, row.model_id)), **row.metrics} for row in entries(db, ModelMetric)]
    metrics = ("accuracy", "precision", "recall", "f1", "crossValidation", "trainingTime", "predictionTime")
    return {"models": data, "charts": {key: [{"label": item["name"], "value": item[key]} for item in data if key in item] for key in metrics},
            "confusionMatrices": [], "status": "unavailable" if not data else "available"}


@router.post("/models/train")
@router.post("/models/{identifier}/actions/retrain")
def train(values: dict, identifier: str | None = None, db=Depends(db_session)):
    version = values.get("datasetVersion")
    candidate = db.scalar(select(Dataset).where(Dataset.version == version)) if isinstance(version, str) else None
    if not candidate or candidate.validation_status != "validated" or candidate.report.get("minimumRowsPerDisease", 0) < 5:
        raise HTTPException(422, "Choose a validated dataset with sufficient independent cases per disease.")
    raise HTTPException(503, "The Stage A training and evaluation workflow is unavailable for deployment.")


@router.post("/models/{identifier}/actions/{action}")
@router.post("/models/{identifier}/{action}")
def model_action(identifier: str, action: str, user=Depends(admin), db=Depends(db_session)):
    row = found(db.get(Model, number(identifier, "ML")))
    if action == "deactivate":
        row.active = False
        audit(db, user, "model_deactivated", identifier)
        db.commit()
        return model_view(db, row)
    raise HTTPException(409, "There is no approved, validated Stage A pipeline available for this operation.")


@router.get("/training-jobs/{identifier}")
def training_job(identifier: str, db=Depends(db_session)):
    row = found(db.get(TrainingJob, number(identifier)))
    return {"id": row.id, "status": row.status, "details": row.details}


@router.get("/consultations")
def consultations(request: Request, db=Depends(db_session)):
    criteria = request.query_params
    return page(request, [data for row in entries(db, Consultation) for data in [consultation_view(db, row)]
                if search_matches(criteria.get("search", ""), data["id"], data["patientId"], data["doctorId"])
                and search_matches(criteria.get("status", ""), data["status"])])


@router.get("/consultations/{identifier}")
def consultation(identifier: str, db=Depends(db_session)):
    return consultation_view(db, found(db.get(Consultation, number(identifier, "CR"))))


def audit_view(db, row):
    user = db.get(User, row.user_id) if row.user_id else None
    return {"id": row.id, "userReference": user.username if user else None, "role": user.role if user else None,
            "action": row.action, "resource": row.resource, "date": stamp(row.created_at), "result": row.result}


@router.get("/audit-logs")
def logs(request: Request, db=Depends(db_session)):
    query = request.query_params
    return page(request, [data for row in entries(db, Audit) for data in [audit_view(db, row)]
                if search_matches(query.get("search", ""), data["action"], data["userReference"], data["resource"])
                and all(search_matches(query.get(key, ""), data[key]) for key in ("role", "action", "date"))])


@router.get("/audit-logs/{identifier}")
def log(identifier: str, db=Depends(db_session)):
    return audit_view(db, found(db.get(Audit, number(identifier))))


report_sources = {"Patient registrations": User, "Doctor registrations": User, "Doctor verification": Verification,
                  "Consultations": Consultation, "Appointments": Appointment, "Model performance": ModelMetric}


@router.get("/reports")
def reports(request: Request):
    return {**page(request, [{"id": index + 1, "name": name, "type": name, "status": "Available"}
                for index, name in enumerate(report_sources) if search_matches(request.query_params.get("type", ""), name)]),
            "permissions": ["export"]}


@router.get("/reports/export")
def export(request: Request, user=Depends(admin), db=Depends(db_session)):
    name = request.query_params.get("type", "")
    model = report_sources.get(name)
    if model is None:
        raise HTTPException(422, "Choose a report type.")
    start = request.query_params.get("from", "")
    end = request.query_params.get("to", "")
    if start and end and start > end:
        raise HTTPException(422, "The date range is invalid.")
    rows = entries(db, model)
    if model is User:
        expected = "patient" if name == "Patient registrations" else "doctor"
        rows = [row for row in rows if row.role == expected]
    counts = Counter(row.created_at.date().isoformat() for row in rows if
                     (not start or row.created_at.date().isoformat() >= start) and (not end or row.created_at.date().isoformat() <= end))
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["report", "date", "count"])
    writer.writerows((name, key, value) for key, value in sorted(counts.items()))
    audit(db, user, "report_exported", name)
    db.commit()
    return Response(output.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="ayurgenix-report.csv"'})


@router.get("/reports/{identifier}")
def report_detail(identifier: str):
    names = list(report_sources)
    index = number(identifier) - 1
    if index >= len(names):
        raise HTTPException(404, "Report not found.")
    return {"id": identifier, "name": names[index], "type": names[index], "status": "Available"}


def enquiry(row):
    return {"id": row.id, "fullName": row.full_name, "email": row.email, "subject": row.subject,
            "message": row.message, "date": stamp(row.created_at), "status": row.status, "permissions": ["edit"]}


@router.get("/contact-enquiries")
def enquiries(request: Request, db=Depends(db_session)):
    return page(request, [enquiry(row) for row in entries(db, Enquiry) if search_matches(
                request.query_params.get("search", ""), row.subject, row.email)])


@router.get("/contact-enquiries/{identifier}")
def enquiry_detail(identifier: str, db=Depends(db_session)):
    return enquiry(found(db.get(Enquiry, number(identifier))))


@router.patch("/contact-enquiries/{identifier}")
def update_enquiry(identifier: str, values: Status, user=Depends(admin), db=Depends(db_session)):
    row = found(db.get(Enquiry, number(identifier)))
    status = values.status.lower()
    if status not in {"new", "in review", "resolved"}:
        raise HTTPException(422, "Choose a supported enquiry status.")
    row.status = status
    audit(db, user, "enquiry_updated", identifier)
    db.commit()
    return enquiry(row)


@router.get("/settings")
def settings_view(user=Depends(admin), db=Depends(db_session)):
    from app.routers.patients import preferences
    return preferences(user, db)


@router.patch("/settings")
def settings_update(values: dict, user=Depends(admin), db=Depends(db_session)):
    from app.routers.patients import Preferences, update_preferences
    from pydantic import ValidationError
    try:
        payload = Preferences.model_validate(values)
    except ValidationError:
        raise HTTPException(422, "Check the administration settings.") from None
    return update_preferences(payload, user, db)
