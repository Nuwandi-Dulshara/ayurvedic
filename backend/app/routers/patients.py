from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import EmailStr, ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.core.files import DOCUMENT, policy, serve, uploads
from app.core.helpers import audit, clinic_now, entries, found, number, page, reference, search_matches, stamp, write_lock
from app.database import db_session
from app.models import Appointment, Consent, Consultation, Conversation, MedicalRecord, Message, Notification, Patient, Prediction, RecordShare, User, UserSetting
from app.schemas.common import Input, Short
from app.security.session import patient, user_required

router = APIRouter()


class Profile(Input):
    fullName: Short | None = None
    dateOfBirth: date | None = None
    gender: Literal["Female", "Male", "Non-binary", "Prefer not to say"] | None = None
    email: EmailStr | None = None
    mobile: Short | None = None
    address: Short | None = None


class Preferences(Input):
    emailUpdates: bool | None = None
    appointmentReminders: bool | None = None
    sharingNotifications: bool | None = None


class RecordInput(Input):
    title: Short
    type: Short
    date: date
    consultationId: str = ""


class Sharing(Input):
    doctorId: Short
    permission: Literal["Share", "Revoke"] = "Share"
    consent: Literal[True]


def profile_row(db, user):
    return found(db.scalar(select(Patient).where(Patient.user_id == user.id)))


@router.get("/patient/profile")
def profile(user=Depends(patient), db=Depends(db_session)):
    return {**profile_row(db, user).details, "id": user.username, "username": user.username,
            "fullName": user.full_name, "email": user.email}


@router.patch("/patient/profile")
def update_profile(values: Profile, user=Depends(patient), db=Depends(db_session)):
    data = values.model_dump(mode="json", exclude_none=True)
    if values.dateOfBirth and (values.dateOfBirth > date.today() or values.dateOfBirth.year < 1900):
        raise HTTPException(422, "Enter a valid date of birth.")
    user.full_name = data.pop("fullName", user.full_name)
    user.email = data.pop("email", user.email).casefold()
    row = profile_row(db, user)
    row.details = {**row.details, **data}
    audit(db, user, "patient_profile_updated", user.username)
    db.commit()
    return profile(user, db)


@router.get("/account/preferences")
@router.get("/patient/settings")
@router.get("/doctor/settings")
def preferences(user=Depends(user_required), db=Depends(db_session)):
    row = db.scalar(select(UserSetting).where(UserSetting.user_id == user.id))
    return row.values if row else {}


@router.patch("/account/preferences")
@router.patch("/patient/settings")
@router.patch("/doctor/settings")
def update_preferences(values: Preferences, user=Depends(user_required), db=Depends(db_session)):
    write_lock(db)
    row = db.scalar(select(UserSetting).where(UserSetting.user_id == user.id))
    if row is None:
        row = UserSetting(user_id=user.id, values={})
        db.add(row)
    row.values = {**row.values, **values.model_dump(exclude_none=True)}
    db.commit()
    return row.values


@router.get("/patient/dashboard")
def dashboard(user=Depends(patient), db=Depends(db_session)):
    predictions = entries(db, Prediction, Prediction.patient_id == user.id)
    consultations = entries(db, Consultation, Consultation.patient_id == user.id)
    appointments = entries(db, Appointment, Appointment.patient_id == user.id,
                           Appointment.date >= clinic_now().date().isoformat(), Appointment.status.in_(("requested", "confirmed", "rescheduled")))
    messages = list(db.scalars(select(Message).join(Conversation).join(Consultation).where(
        Consultation.patient_id == user.id, Consultation.status == "accepted", Message.sender_id != user.id)
        .order_by(Message.id.desc())))
    notices = entries(db, Notification, Notification.user_id == user.id)
    return {"summary": {"predictions": len(predictions), "consultationRequests": len(consultations),
                        "upcomingAppointments": len(appointments), "unreadMessages": sum(m.read_at is None for m in messages)},
            "recentPredictions": [{"title": reference("PR", item.id), "date": stamp(item.created_at), "status": item.status} for item in predictions[:5]],
            "upcomingAppointments": [{"title": reference("AP", item.id), "date": item.date, "status": item.status} for item in appointments[:5]],
            "recentMessages": [{"title": "Consultation message", "date": stamp(item.created_at)} for item in messages[:5]],
            "notifications": [{"title": item.title, "date": stamp(item.created_at)} for item in notices[:5]]}


def owned_record(db, user, identifier):
    return found(db.scalar(select(MedicalRecord).where(MedicalRecord.id == number(identifier, "MR"),
                 MedicalRecord.patient_id == user.id, MedicalRecord.archived.is_(False))))


def record_view(db, row, owner=True):
    shares = entries(db, RecordShare, RecordShare.record_id == row.id, RecordShare.active.is_(True))
    consultation = db.get(Consultation, row.consultation_id) if row.consultation_id else None
    return {"id": reference("MR", row.id), **row.details, "consultationId": reference("CR", consultation.id) if consultation else None,
            "doctorName": db.get(User, consultation.doctor_id).full_name if consultation else None, "filename": row.file["name"],
            "sharingStatus": "Shared" if shares else "Private", "permissions": ["download", "sharing", "edit", "archive"] if owner else ["download"],
            **({"shares": [{"id": value.id, "doctorId": db.get(User, value.doctor_id).username} for value in shares]} if owner else {})}


@router.get("/medical-records/upload-policy")
def record_policy(user=Depends(patient)):
    return policy(DOCUMENT)


@router.get("/medical-records")
@router.get("/patient/medical-records")
def records(request: Request, user=Depends(patient), db=Depends(db_session)):
    return page(request, [record_view(db, row) for row in entries(db, MedicalRecord, MedicalRecord.patient_id == user.id,
                 MedicalRecord.archived.is_(False)) if search_matches(request.query_params.get("search", ""), row.details["title"])])


@router.get("/medical-records/{identifier}")
@router.get("/patient/medical-records/{identifier}")
def record_details(identifier: str, user=Depends(patient), db=Depends(db_session)):
    return record_view(db, owned_record(db, user, identifier))


def store_record(db, user, form):
    try:
        model = RecordInput.model_validate({key: value for key, value in form.items() if key != "file"})
    except ValidationError:
        raise HTTPException(422, "Check the medical record fields.") from None
    consultation_id = None
    if model.consultationId:
        consultation_id = number(model.consultationId, "CR")
        found(db.scalar(select(Consultation).where(Consultation.id == consultation_id, Consultation.patient_id == user.id)))
    with uploads() as save:
        row = MedicalRecord(patient_id=user.id, consultation_id=consultation_id, file=save(form.get("file"), DOCUMENT),
                            details=model.model_dump(mode="json", exclude={"consultationId"}))
        db.add(row)
        db.flush()
        audit(db, user, "medical_record_uploaded", reference("MR", row.id))
        db.commit()
    return record_view(db, row)


@router.post("/medical-records", status_code=201)
@router.post("/patient/medical-records", status_code=201)
async def upload_record(request: Request, user=Depends(patient), db=Depends(db_session)):
    async with request.form(max_files=1, max_fields=8) as form:
        return await run_in_threadpool(store_record, db, user, form)


@router.patch("/medical-records/{identifier}")
@router.patch("/patient/medical-records/{identifier}")
def edit_record(identifier: str, values: RecordInput, user=Depends(patient), db=Depends(db_session)):
    row = owned_record(db, user, identifier)
    if values.consultationId:
        key = number(values.consultationId, "CR")
        found(db.scalar(select(Consultation).where(Consultation.id == key, Consultation.patient_id == user.id)))
        row.consultation_id = key
    row.details = values.model_dump(mode="json", exclude={"consultationId"})
    audit(db, user, "medical_record_updated", identifier)
    db.commit()
    return record_view(db, row)


@router.post("/medical-records/{identifier}/actions/archive")
@router.delete("/patient/medical-records/{identifier}")
def archive_record(identifier: str, user=Depends(patient), db=Depends(db_session)):
    row = owned_record(db, user, identifier)
    row.archived = True
    audit(db, user, "medical_record_archived", identifier)
    db.commit()
    return {"status": "archived"}


@router.post("/medical-records/{identifier}/actions/sharing")
@router.post("/patient/medical-records/{identifier}/share")
def share(identifier: str, values: Sharing, user=Depends(patient), db=Depends(db_session)):
    write_lock(db)
    row = owned_record(db, user, identifier)
    doctor = found(db.scalar(select(User).where(User.username == values.doctorId.upper(), User.role == "doctor")))
    grant = db.scalar(select(RecordShare).where(RecordShare.record_id == row.id, RecordShare.doctor_id == doctor.id))
    if values.permission == "Share":
        found(db.scalar(select(Consultation).where(Consultation.patient_id == user.id, Consultation.doctor_id == doctor.id,
              Consultation.status.in_(("accepted", "completed"))).limit(1)))
        consent = Consent(user_id=user.id, purpose="medical_record", details={"record": identifier, "doctor": doctor.username})
        db.add(consent)
        db.flush()
        if grant:
            grant.active = True
            grant.consent_id = consent.id
        else:
            db.add(RecordShare(record_id=row.id, doctor_id=doctor.id, consent_id=consent.id))
    elif grant:
        grant.active = False
    audit(db, user, "medical_record_" + values.permission.lower(), identifier)
    db.commit()
    return record_view(db, row)


@router.delete("/patient/medical-records/{identifier}/shares/{share_id}")
def revoke(identifier: str, share_id: int, user=Depends(patient), db=Depends(db_session)):
    row = owned_record(db, user, identifier)
    grant = found(db.scalar(select(RecordShare).where(RecordShare.record_id == row.id, RecordShare.id == share_id)))
    grant.active = False
    audit(db, user, "medical_record_revoke", identifier)
    db.commit()
    return record_view(db, row)


@router.get("/medical-records/{identifier}/download")
def download_record(identifier: str, user=Depends(user_required), db=Depends(db_session)):
    if user.role == "patient":
        row = owned_record(db, user, identifier)
    elif user.role == "doctor":
        from app.security.session import doctor_for
        doctor = doctor_for(db, user)
        if not doctor or doctor.verification_status != "approved":
            raise HTTPException(404, "File unavailable.")
        row = found(db.scalar(select(MedicalRecord).join(RecordShare).where(MedicalRecord.id == number(identifier, "MR"),
                    MedicalRecord.archived.is_(False), RecordShare.doctor_id == user.id, RecordShare.active.is_(True))))
    else:
        raise HTTPException(404, "File unavailable.")
    response = serve(row.file)
    audit(db, user, "medical_file_access", identifier)
    db.commit()
    return response
