from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.core.files import DOCUMENT, policy, serve, uploads
from app.core.helpers import audit, entries, found, notify, number, page, search_matches, stamp, write_lock
from app.database import db_session
from app.models import Doctor, DoctorDocument, DoctorQualification, User, Verification
from app.schemas.common import Input, Long
from app.security.session import admin, doctor, doctor_for, user_required

router = APIRouter()
transitions = {
    "pending": {"review": "under_review"},
    "under_review": {"approve": "approved", "reject": "rejected", "request-documents": "additional_documents_required"},
    "additional_documents_required": {"review": "under_review"},
    "approved": {"suspend": "suspended", "revoke": "revoked"},
    "suspended": {"review": "under_review", "revoke": "revoked"},
    "rejected": {"review": "under_review"},
    "revoked": {},
}


class Decision(Input):
    reason: Long
    evidence: Long | None = None


def summary(db, record):
    user = db.get(User, record.user_id)
    return {"id": record.id, "doctorId": user.username, "fullName": user.full_name,
            "registrationNumber": record.registration_number, "authority": record.details.get("registeringAuthority"),
            "specialization": record.details.get("specializations"), "district": record.district,
            "submittedAt": stamp(record.created_at), "verificationStatus": record.verification_status}


def verification_view(db, record, administrator=False):
    history = entries(db, Verification, Verification.doctor_id == record.id)
    documents = entries(db, DoctorDocument, DoctorDocument.doctor_id == record.id)
    recent = history[0] if history else None
    result = {**summary(db, record), "status": record.verification_status,
              "requirements": "Credential verification requires confirmation from the registration authority.",
              "feedback": recent.reason if recent else None,
              "requiredAdditionalDocuments": recent.reason if recent and recent.status == "additional_documents_required" else None,
              "documents": [{"id": file.id, "name": file.file["name"], "status": file.kind, "submittedAt": stamp(file.created_at)} for file in documents],
              "history": [{"id": row.id, "status": row.status, "reason": row.reason, "date": stamp(row.created_at)} for row in history],
              "permissions": list(transitions[record.verification_status]) if administrator else
              ["resubmit"] if record.verification_status in {"additional_documents_required", "rejected"} else [],
              "uploadPolicy": policy(DOCUMENT)}
    if administrator:
        result.update({"email": db.get(User, record.user_id).email, "clinicAddress": record.details.get("clinicAddress"),
                       "qualifications": [row.details["degree"] for row in entries(db, DoctorQualification, DoctorQualification.doctor_id == record.id)],
                       "officialVerification": next((row.evidence for row in history if row.evidence), None)})
    return result


@router.get("/doctor/verification")
def status(user=Depends(doctor), db=Depends(db_session)):
    return verification_view(db, found(doctor_for(db, user)))


@router.get("/admin/verifications")
def queue(request: Request, user=Depends(admin), db=Depends(db_session)):
    query = request.query_params
    rows = []
    for doctor_record in entries(db, Doctor):
        data = summary(db, doctor_record)
        if not search_matches(query.get("search", ""), data["fullName"], data["doctorId"], data["registrationNumber"]):
            continue
        if not all(search_matches(query.get(key, "").replace(" ", "_") if key == "status" else query.get(key, ""),
                                  data[field]) for key, field in (("status", "verificationStatus"), ("date", "submittedAt"),
                                                                 ("district", "district"), ("specialization", "specialization"))):
            continue
        rows.append({**data, "permissions": list(transitions[doctor_record.verification_status])})
    return page(request, rows)


@router.get("/admin/verifications/{identifier}")
def detail(identifier: str, user=Depends(admin), db=Depends(db_session)):
    return verification_view(db, found(db.get(Doctor, number(identifier))), administrator=True)


@router.post("/admin/verifications/{identifier}/actions/{action}")
@router.post("/admin/verifications/{identifier}/{action}")
def decide(identifier: str, action: str, values: Decision, user=Depends(admin), db=Depends(db_session)):
    write_lock(db)
    record = found(db.get(Doctor, number(identifier)))
    status = transitions[record.verification_status].get(action)
    if not status:
        raise HTTPException(409, "This verification transition is unavailable.")
    if action == "approve" and not values.evidence:
        raise HTTPException(422, "Record the official credential-check evidence before approval.")
    record.verification_status = status
    db.add(Verification(doctor_id=record.id, reviewer_id=user.id, status=status, reason=values.reason, evidence=values.evidence or ""))
    notify(db, record.user_id, "Doctor verification status updated", "verification")
    audit(db, user, "verification_" + action, db.get(User, record.user_id).username)
    db.commit()
    return verification_view(db, record, administrator=True)


def store_documents(db, user, form):
    write_lock(db)
    record = found(doctor_for(db, user))
    if record.verification_status not in {"additional_documents_required", "rejected"}:
        raise HTTPException(409, "Document resubmission is unavailable in this status.")
    files = form.getlist("documents")
    if not files:
        raise HTTPException(422, "Select a document to resubmit.")
    with uploads() as store:
        for file in files:
            db.add(DoctorDocument(doctor_id=record.id, kind="resubmitted", file=store(file, DOCUMENT)))
        record.verification_status = "pending"
        db.add(Verification(doctor_id=record.id, status="pending", reason="Documents resubmitted."))
        audit(db, user, "verification_resubmitted", user.username)
        db.commit()
    return verification_view(db, record)


@router.post("/doctor/verification/documents")
@router.post("/doctor/verification/resubmit")
async def resubmit(request: Request, user=Depends(doctor), db=Depends(db_session)):
    async with request.form(max_files=12, max_fields=2) as form:
        return await run_in_threadpool(store_documents, db, user, form)


@router.get("/verification/documents/{identifier}")
def download(identifier: str, user=Depends(user_required), db=Depends(db_session)):
    document = found(db.get(DoctorDocument, number(identifier)))
    record = db.get(Doctor, document.doctor_id)
    if user.role != "admin" and record.user_id != user.id:
        raise HTTPException(404, "File unavailable.")
    response = serve(document.file)
    audit(db, user, "verification_file_access", document.id)
    db.commit()
    return response
