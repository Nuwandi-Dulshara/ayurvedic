from datetime import date, time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select

from app.core.helpers import audit, clinic_now, entries, found, notify, number, page, reference, search_matches, stamp, write_lock
from app.database import db_session
from app.models import Appointment, Availability, ClinicalNote, Consultation, Conversation, DoctorLanguage, DoctorQualification, MedicalRecord, Message, RecordShare, User, Verification
from app.routers.patients import Profile, record_view
from app.schemas.common import Input, Long, Short
from app.security.session import doctor, doctor_for, verified_doctor

router = APIRouter()


class DoctorProfile(Profile):
    registrationNumber: Short | None = None
    registeringAuthority: Short | None = None
    specialization: Short | None = None
    experience: int | None = Field(default=None, ge=0, le=100)
    clinicName: Short | None = None
    district: Short | None = None
    city: Short | None = None
    clinicAddress: Short | None = None
    languages: Short | None = None
    consultationType: Literal["Physical", "Online", "Both"] | None = None
    consultationFee: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class Slot(Input):
    date: str = ""
    weekday: str = ""
    startTime: str = ""
    endTime: str = ""
    appointmentDuration: int = Field(default=0, ge=0, le=240)
    consultationType: str = ""
    reason: str = ""


class Note(Input):
    patientId: Short
    consultationId: Short
    assessmentDate: date
    notes: Long
    followUp: str = Field(default="", max_length=12000)


def view_profile(db, user):
    row = found(doctor_for(db, user))
    return {**row.details, "id": user.username, "username": user.username, "fullName": user.full_name,
            "email": user.email, "registrationNumber": row.registration_number, "district": row.district, "city": row.city,
            "specialization": row.details.get("specializations"), "experience": row.details.get("yearsOfExperience"),
            "verificationStatus": row.verification_status,
            "qualifications": [item.details["degree"] for item in entries(db, DoctorQualification, DoctorQualification.doctor_id == row.id)]}


@router.get("/doctor/profile")
def profile(user=Depends(doctor), db=Depends(db_session)):
    return view_profile(db, user)


@router.patch("/doctor/profile")
def update_profile(values: DoctorProfile, user=Depends(doctor), db=Depends(db_session)):
    write_lock(db)
    row = found(doctor_for(db, user))
    data = values.model_dump(mode="json", exclude_none=True)
    changed = any(key in data and data[key] != view_profile(db, user).get(key) for key in
                  ("fullName", "registrationNumber", "registeringAuthority", "specialization", "experience", "clinicName"))
    user.full_name = data.pop("fullName", user.full_name)
    user.email = data.pop("email", user.email).casefold()
    row.registration_number = data.pop("registrationNumber", row.registration_number).upper()
    row.district = data.pop("district", row.district)
    row.city = data.pop("city", row.city)
    for key, mapped in (("specialization", "specializations"), ("experience", "yearsOfExperience")):
        if key in data:
            data[mapped] = data.pop(key)
    if "languages" in data:
        for language in entries(db, DoctorLanguage, DoctorLanguage.doctor_id == row.id):
            db.delete(language)
        for language in {part.strip() for part in data["languages"].split(",") if part.strip()}:
            db.add(DoctorLanguage(doctor_id=row.id, name=language))
    row.details = {**row.details, **data}
    if changed and row.verification_status == "approved":
        row.verification_status = "pending"
        db.add(Verification(doctor_id=row.id, status="pending", reason="Professional credentials changed."))
        notify(db, user.id, "Credential changes require review", "verification")
    audit(db, user, "doctor_profile_updated", user.username)
    db.commit()
    return view_profile(db, user)


def relationships(db, doctor_id):
    return entries(db, Consultation, Consultation.doctor_id == doctor_id, Consultation.status.in_(("accepted", "completed")))


@router.get("/doctor/dashboard")
def dashboard(user=Depends(verified_doctor), db=Depends(db_session)):
    consultations = entries(db, Consultation, Consultation.doctor_id == user.id)
    appointments = entries(db, Appointment, Appointment.doctor_id == user.id, Appointment.status.in_(("requested", "confirmed", "rescheduled")))
    today = clinic_now().date().isoformat()
    current = [item for item in appointments if item.date == today]
    upcoming = [item for item in appointments if item.date >= today]
    mail = list(db.scalars(select(Message).join(Conversation).join(Consultation).where(
        Consultation.doctor_id == user.id, Consultation.status == "accepted", Message.sender_id != user.id)
        .order_by(Message.id.desc())))
    return {"summary": {"totalPatients": len({x.patient_id for x in relationships(db, user.id)}),
                        "pendingRequests": sum(x.status == "pending" for x in consultations),
                        "acceptedConsultations": sum(x.status == "accepted" for x in consultations),
                        "completedConsultations": sum(x.status == "completed" for x in consultations),
                        "todayAppointments": len(current), "upcomingAppointments": len(upcoming),
                        "unreadMessages": sum(x.read_at is None for x in mail)},
            "recentRequests": [{"title": reference("CR", x.id), "date": stamp(x.created_at), "status": x.status} for x in consultations[:5]],
            "todaySchedule": [{"title": reference("AP", x.id), "date": x.date, "status": x.status} for x in current[:5]],
            "upcomingAppointments": [{"title": reference("AP", x.id), "date": x.date, "status": x.status} for x in upcoming[:5]],
            "recentMessages": [{"title": "Consultation message", "date": stamp(x.created_at)} for x in mail[:5]]}


def patient_details(db, actor, related):
    patient = db.get(User, related[0].patient_id)
    return {"id": patient.username, "fullName": patient.full_name,
            "lastConsultation": stamp(related[0].created_at),
            "sharedHealthInformation": any(row.consent_id for row in related),
            "sharedSymptoms": [row.details["symptomSummary"] for row in related if row.consent_id and row.details.get("symptomSummary")],
            "sharedPredictions": [reference("PR", row.prediction_id) for row in related if row.consent_id and row.prediction_id],
            "consultationHistory": [reference("CR", row.id) for row in related]}


@router.get("/doctor/patients")
def patients(request: Request, user=Depends(verified_doctor), db=Depends(db_session)):
    grouped = {}
    for row in relationships(db, user.id):
        grouped.setdefault(row.patient_id, []).append(row)
    return page(request, [value for rows in grouped.values() for value in [patient_details(db, user, rows)]
                          if search_matches(request.query_params.get("search", ""), value["fullName"], value["id"])])


def doctor_patient(db, actor, identifier):
    key = number(identifier, "P")
    return found([row for row in relationships(db, actor.id) if row.patient_id == key] or None)


@router.get("/doctor/patients/{identifier}")
def patient_info(identifier: str, user=Depends(verified_doctor), db=Depends(db_session)):
    return patient_details(db, user, doctor_patient(db, user, identifier))


def shared_records(db, user):
    return select(MedicalRecord).join(RecordShare).where(RecordShare.doctor_id == user.id,
           RecordShare.active.is_(True), MedicalRecord.archived.is_(False))


@router.get("/doctor/health-records")
def health_records(request: Request, user=Depends(verified_doctor), db=Depends(db_session)):
    return page(request, [{**record_view(db, row, owner=False), "patientName": db.get(User, row.patient_id).full_name}
                          for row in db.scalars(shared_records(db, user))])


@router.get("/doctor/patients/{identifier}/records")
def patient_records(identifier: str, request: Request, user=Depends(verified_doctor), db=Depends(db_session)):
    related = doctor_patient(db, user, identifier)
    return page(request, [record_view(db, row, owner=False) for row in db.scalars(
                shared_records(db, user).where(MedicalRecord.patient_id == related[0].patient_id))])


@router.get("/doctor/health-records/{identifier}")
def health_record(identifier: str, user=Depends(verified_doctor), db=Depends(db_session)):
    row = found(db.scalar(shared_records(db, user).where(MedicalRecord.id == number(identifier, "MR"))))
    return {**record_view(db, row, owner=False), "patientName": db.get(User, row.patient_id).full_name}


def slot_view(row):
    return {"id": row.id, "date": row.date, "weekday": row.weekday, "startTime": row.start, "endTime": row.end,
            "appointmentDuration": row.duration, "consultationType": row.consultation_type, "status": row.status,
            "permissions": ["remove"] + (["edit", "block"] if row.status == "available" else ["unblock"] if row.start else [])}


def owned_slot(db, user, identifier):
    return found(db.scalar(select(Availability).where(Availability.doctor_id == user.id, Availability.id == number(identifier))))


def protect_booked_times(db, row):
    appointments = entries(db, Appointment, Appointment.doctor_id == row.doctor_id,
                           Appointment.status == "confirmed", Appointment.date >= clinic_now().date().isoformat())
    if any((item.date == row.date if row.date else date.fromisoformat(item.date).strftime("%A") == row.weekday)
           and (not row.start or row.start <= item.time < row.end) for item in appointments):
        raise HTTPException(409, "This availability includes a confirmed appointment. Reschedule that appointment first.")


@router.get("/doctor/availability")
def availability(request: Request, user=Depends(verified_doctor), db=Depends(db_session)):
    return page(request, [slot_view(row) for row in entries(db, Availability, Availability.doctor_id == user.id)
                          if not request.query_params.get("status") or row.status == request.query_params["status"]])


@router.get("/doctor/availability/{identifier}")
def availability_detail(identifier: str, user=Depends(verified_doctor), db=Depends(db_session)):
    return slot_view(owned_slot(db, user, identifier))


def set_slot(db, row, values):
    try:
        if values.date and date.fromisoformat(values.date) < clinic_now().date():
            raise ValueError
        if not values.date and values.weekday not in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
            raise ValueError
        blocked = bool(values.reason and not values.startTime)
        if not blocked and (time.fromisoformat(values.startTime) >= time.fromisoformat(values.endTime)
             or values.appointmentDuration < 1 or values.consultationType not in {"Physical", "Online", "Both"}):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Choose a valid availability date and time range.") from None
    candidates = entries(db, Availability, Availability.doctor_id == row.doctor_id, Availability.status == "available")
    if not blocked and any(other.id != row.id and other.date == (values.date or None)
            and other.weekday == values.weekday and other.start < values.endTime and other.end > values.startTime
            for other in candidates):
        raise HTTPException(409, "Availability overlaps an existing time range.")
    row.date = values.date or None
    row.weekday, row.start, row.end = values.weekday, values.startTime, values.endTime
    row.duration, row.consultation_type = values.appointmentDuration, values.consultationType
    row.status = "blocked" if blocked else "available"


@router.post("/doctor/availability", status_code=201)
def create_slot(values: Slot, user=Depends(verified_doctor), db=Depends(db_session)):
    write_lock(db)
    row = Availability(doctor_id=user.id)
    set_slot(db, row, values)
    db.add(row)
    db.commit()
    return slot_view(row)


@router.patch("/doctor/availability/{identifier}")
def edit_slot(identifier: str, values: Slot, user=Depends(verified_doctor), db=Depends(db_session)):
    write_lock(db)
    row = owned_slot(db, user, identifier)
    protect_booked_times(db, row)
    set_slot(db, row, values)
    db.commit()
    return slot_view(row)


@router.delete("/doctor/availability/{identifier}")
@router.post("/doctor/availability/{identifier}/actions/remove")
def remove_slot(identifier: str, user=Depends(verified_doctor), db=Depends(db_session)):
    write_lock(db)
    row = owned_slot(db, user, identifier)
    protect_booked_times(db, row)
    db.delete(row)
    db.commit()
    return {"status": "removed"}


@router.post("/doctor/availability/{identifier}/actions/block")
def block_slot(identifier: str, user=Depends(verified_doctor), db=Depends(db_session)):
    write_lock(db)
    row = owned_slot(db, user, identifier)
    protect_booked_times(db, row)
    row.status = "blocked"
    db.commit()
    return slot_view(row)


@router.post("/doctor/availability/{identifier}/actions/unblock")
def unblock_slot(identifier: str, user=Depends(verified_doctor), db=Depends(db_session)):
    write_lock(db)
    row = owned_slot(db, user, identifier)
    if row.status != "blocked" or not row.start:
        raise HTTPException(409, "Only blocked time ranges can be unblocked.")
    set_slot(db, row, Slot(date=row.date or "", weekday=row.weekday, startTime=row.start, endTime=row.end,
                           appointmentDuration=row.duration, consultationType=row.consultation_type))
    db.commit()
    return slot_view(row)


def note_view(db, row):
    person = db.get(User, row.patient_id)
    return {"id": row.id, "patientName": person.full_name, "patientId": person.username,
            "consultationId": reference("CR", row.consultation_id), **row.details, "permissions": ["edit"]}


@router.get("/doctor/medical-notes")
@router.get("/doctor/clinical-notes")
def notes(request: Request, user=Depends(verified_doctor), db=Depends(db_session)):
    return page(request, [note_view(db, item) for item in entries(db, ClinicalNote, ClinicalNote.doctor_id == user.id)])


@router.get("/doctor/medical-notes/{identifier}")
@router.get("/doctor/clinical-notes/{identifier}")
def note(identifier: str, user=Depends(verified_doctor), db=Depends(db_session)):
    return note_view(db, found(db.scalar(select(ClinicalNote).where(ClinicalNote.doctor_id == user.id, ClinicalNote.id == number(identifier)))))


def save_note(db, user, values, identifier=None):
    consultation = found(db.scalar(select(Consultation).where(Consultation.id == number(values.consultationId, "CR"),
                         Consultation.patient_id == number(values.patientId, "P"), Consultation.doctor_id == user.id,
                         Consultation.status.in_(("accepted", "completed")))))
    if identifier:
        row = found(db.scalar(select(ClinicalNote).where(ClinicalNote.id == number(identifier), ClinicalNote.doctor_id == user.id,
                              ClinicalNote.consultation_id == consultation.id)))
    else:
        row = ClinicalNote(doctor_id=user.id, consultation_id=consultation.id, patient_id=consultation.patient_id)
        db.add(row)
    row.details = values.model_dump(mode="json", exclude={"patientId", "consultationId"})
    db.flush()
    audit(db, user, "clinical_note_saved", row.id)
    db.commit()
    return note_view(db, row)


@router.post("/doctor/medical-notes", status_code=201)
@router.post("/doctor/clinical-notes", status_code=201)
def create_note(values: Note, user=Depends(verified_doctor), db=Depends(db_session)):
    return save_note(db, user, values)


@router.patch("/doctor/medical-notes/{identifier}")
@router.patch("/doctor/clinical-notes/{identifier}")
def edit_note(identifier: str, values: Note, user=Depends(verified_doctor), db=Depends(db_session)):
    return save_note(db, user, values, identifier)
