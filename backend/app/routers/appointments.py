from datetime import date as calendar_date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import HttpUrl, field_validator
from sqlalchemy import or_

from app.core.helpers import audit, clinic_now, entries, found, notify, number, page, reference, stamp, write_lock
from app.database import db_session
from app.models import Appointment, AppointmentHistory, Availability, Consultation, User
from app.routers.consultations import care_user, eligible_doctor, participant
from app.schemas.common import Input, Short

router = APIRouter()
reserved = ("requested", "confirmed", "rescheduled")


class RequestAppointment(Input):
    consultationId: Short
    date: calendar_date
    time: Short
    consultationType: Literal["Online", "Physical"]
    notes: str = ""


class Change(Input):
    date: calendar_date | None = None
    time: str = ""
    reason: str = ""
    meetingUrl: HttpUrl | None = None

    @field_validator("meetingUrl", mode="before")
    @classmethod
    def optional_meeting_url(cls, value):
        return value or None


def appointment_actions(row, user, consultation):
    if row.status not in reserved:
        return []
    actions = ["cancel"]
    if consultation.status != "accepted":
        return actions
    actions.append("reschedule")
    if row.status in {"requested", "rescheduled"} and row.requested_by != user.id:
        actions.append("confirm")
    if row.status == "confirmed" and user.role == "doctor":
        actions.append("complete")
    return actions


def appointment_view(db, row, user):
    from app.security.session import doctor_for
    related = db.get(Consultation, row.consultation_id)
    clinician = db.get(User, row.doctor_id)
    profile = doctor_for(db, clinician)
    return {"id": reference("AP", row.id), "doctorName": clinician.full_name, "patientName": db.get(User, row.patient_id).full_name,
            "consultationId": reference("CR", related.id), "date": row.date, "time": row.time, "duration": row.duration,
            "status": row.status, **{key: value for key, value in row.details.items() if key != "meetingUrl"},
            "meetingUrl": row.details.get("meetingUrl") if row.status in {"confirmed", "completed"} else None,
            "permissions": appointment_actions(row, user, related),
            "clinicAddress": profile.details.get("clinicAddress") if row.details["consultationType"] == "Physical" else None,
            "history": [{"status": item.status, "date": stamp(item.created_at), **item.details}
                        for item in entries(db, AppointmentHistory, AppointmentHistory.appointment_id == row.id)]}


def minutes(value):
    if len(value) != 5 or value[2] != ":":
        raise ValueError
    time = datetime.strptime(value, "%H:%M").time()
    return 60 * time.hour + time.minute


def find_slot(db, consultation, day, time, kind, current=None):
    if not eligible_doctor(db, consultation.doctor_id):
        raise HTTPException(409, "The doctor is unavailable.")
    date_key = day.isoformat()
    try:
        moment = minutes(time)
        if datetime.combine(day, datetime.strptime(time, "%H:%M").time()) <= clinic_now():
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Choose a future appointment date and time.") from None
    weekday = day.strftime("%A")
    windows = entries(db, Availability, Availability.doctor_id == consultation.doctor_id,
                      or_(Availability.date == date_key, (Availability.date.is_(None) & (Availability.weekday == weekday))))
    durations = [row.duration for row in windows if row.status == "available" and row.duration > 0
                 and row.consultation_type in {kind, "Both"} and minutes(row.start) <= moment
                 and moment + row.duration <= minutes(row.end) and (moment - minutes(row.start)) % row.duration == 0]
    if not durations:
        raise HTTPException(409, "This time is outside the doctor's available slots.")
    duration = durations[0]
    if any(row.status == "blocked" and (not row.start or minutes(row.start) < moment + duration and minutes(row.end) > moment)
           for row in windows):
        raise HTTPException(409, "The selected time is blocked.")
    reservations = entries(db, Appointment, Appointment.date == date_key, Appointment.status.in_(reserved),
                          or_(Appointment.doctor_id == consultation.doctor_id, Appointment.patient_id == consultation.patient_id))
    if any(row.id != current and minutes(row.time) < moment + duration and minutes(row.time) + row.duration > moment
           for row in reservations):
        raise HTTPException(409, "This appointment overlaps an existing reservation.")
    return duration


def record_change(db, row, user, reason=""):
    db.add(AppointmentHistory(appointment_id=row.id, actor_id=user.id, status=row.status,
                              details={"appointmentDate": row.date, "time": row.time, "reason": reason}))
    notify(db, row.patient_id if user.role == "doctor" else row.doctor_id, "Appointment " + row.status, "appointment")
    audit(db, user, "appointment_" + row.status, reference("AP", row.id))


def owned(db, user, identifier):
    predicate = Appointment.doctor_id if user.role == "doctor" else Appointment.patient_id
    return found(next(iter(entries(db, Appointment, Appointment.id == number(identifier, "AP"), predicate == user.id)), None))


@router.get("/appointments")
def list_appointments(request: Request, user=Depends(care_user), db=Depends(db_session)):
    predicate = Appointment.doctor_id if user.role == "doctor" else Appointment.patient_id
    view = request.query_params.get("view")
    status = request.query_params.get("status", "").lower()
    today = clinic_now().date().isoformat()
    return page(request, [appointment_view(db, row, user) for row in entries(db, Appointment, predicate == user.id)
                if (not status or row.status == status) and (not view or
                    (row.status in reserved and row.date >= today) == (view == "upcoming"))])


@router.get("/appointments/{identifier}")
def details(identifier: str, user=Depends(care_user), db=Depends(db_session)):
    return appointment_view(db, owned(db, user, identifier), user)


@router.post("/appointments", status_code=201)
def request_appointment(values: RequestAppointment, user=Depends(care_user), db=Depends(db_session)):
    write_lock(db)
    consultation = participant(db, user, values.consultationId, accepted=True)
    if values.consultationType != consultation.details["consultationType"]:
        raise HTTPException(422, "Use the consultation’s approved type.")
    duration = find_slot(db, consultation, values.date, values.time, values.consultationType)
    row = Appointment(consultation_id=consultation.id, patient_id=consultation.patient_id, doctor_id=consultation.doctor_id,
                      requested_by=user.id, date=values.date.isoformat(), time=values.time, duration=duration,
                      details={"consultationType": values.consultationType, "notes": values.notes})
    db.add(row)
    db.flush()
    record_change(db, row, user)
    db.commit()
    return appointment_view(db, row, user)


@router.post("/appointments/{identifier}/actions/{action}")
@router.post("/appointments/{identifier}/{action}")
def update(identifier: str, action: str, values: Change, user=Depends(care_user), db=Depends(db_session)):
    write_lock(db)
    row = owned(db, user, identifier)
    consultation = db.get(Consultation, row.consultation_id)
    if action not in appointment_actions(row, user, consultation):
        raise HTTPException(409, "This appointment transition is unavailable.")
    if values.meetingUrl and (action != "confirm" or user.role != "doctor"
                             or row.details["consultationType"] != "Online" or values.meetingUrl.scheme != "https"
                             or values.meetingUrl.username or values.meetingUrl.password):
        raise HTTPException(422, "Only the doctor can supply a secure meeting link for an online confirmation.")
    if action == "reschedule":
        if not values.date or not values.time:
            raise HTTPException(422, "Select a new appointment date and time.")
        row.duration = find_slot(db, consultation, values.date, values.time, row.details["consultationType"], row.id)
        row.date, row.time, row.requested_by = values.date.isoformat(), values.time, user.id
    elif action == "confirm":
        row.duration = find_slot(db, consultation, calendar_date.fromisoformat(row.date), row.time, row.details["consultationType"], row.id)
        if values.meetingUrl:
            row.details = {**row.details, "meetingUrl": str(values.meetingUrl)}
    elif action == "complete" and datetime.fromisoformat(row.date + "T" + row.time) > clinic_now():
        raise HTTPException(409, "A future appointment cannot be completed.")
    row.status = {"confirm": "confirmed", "reschedule": "rescheduled", "cancel": "cancelled", "complete": "completed"}[action]
    record_change(db, row, user, values.reason)
    db.commit()
    return appointment_view(db, row, user)
