from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select

from app.core.helpers import audit, clinic_now, entries, found, notify, number, page, reference, search_matches, stamp, write_lock
from app.database import db_session
from app.models import Appointment, AppointmentHistory, Consent, Consultation, Conversation, Prediction, User
from app.routers.public import visible_doctor
from app.schemas.common import Input, Long, Short
from app.security.session import doctor_for, patient, user_required

router = APIRouter()


class RequestConsultation(Input):
    doctorId: Short
    predictionReference: str = ""
    reason: Long
    symptomSummary: str = Field(default="", max_length=12000)
    preferredDate: str = ""
    consultationType: Literal["Online", "Physical"]
    healthRecordConsent: bool = False


class Decision(Input):
    reason: str = Field(default="", max_length=2500)


def care_actor(user, db):
    if user.role == "patient":
        return user
    if user.role == "doctor":
        profile = doctor_for(db, user)
        if profile and profile.verification_status == "approved":
            return user
    raise HTTPException(403, "This care workflow requires a patient or verified doctor account.")


def care_user(user=Depends(user_required), db=Depends(db_session)):
    return care_actor(user, db)


def participant(db, user, identifier, accepted=False):
    predicate = Consultation.patient_id if user.role == "patient" else Consultation.doctor_id
    row = found(db.scalar(select(Consultation).where(Consultation.id == number(identifier, "CR"), predicate == user.id)))
    if accepted and row.status != "accepted":
        raise HTTPException(409, "An accepted consultation is required.")
    return row


def eligible_doctor(db, user_id):
    person = db.get(User, user_id)
    profile = doctor_for(db, person) if person else None
    return bool(person and person.status == "active" and profile and profile.verification_status == "approved")


def consultation_actions(row, user):
    if row.status == "pending":
        return ["cancel"] if user.role == "patient" else ["accept", "decline"]
    if row.status == "accepted":
        return ["cancel"] if user.role == "patient" else ["cancel", "complete"]
    return []


def consultation_view(db, row, user=None):
    patient = db.get(User, row.patient_id)
    doctor = db.get(User, row.doctor_id)
    public = {"id": reference("CR", row.id), "patientId": patient.username, "doctorId": doctor.username,
              "requestedAt": stamp(row.created_at), "consultationType": row.details["consultationType"], "status": row.status}
    if user:
        public.update({**row.details, "patientName": patient.full_name, "doctorName": doctor.full_name,
                       "permissions": consultation_actions(row, user),
                       "predictionReference": reference("PR", row.prediction_id) if row.prediction_id and row.consent_id else None})
    return public


@router.get("/consultations")
def consultations(request: Request, user=Depends(care_user), db=Depends(db_session)):
    predicate = Consultation.patient_id if user.role == "patient" else Consultation.doctor_id
    return page(request, [item for row in entries(db, Consultation, predicate == user.id)
                if search_matches(request.query_params.get("status", ""), row.status)
                for item in [consultation_view(db, row, user)]
                if search_matches(request.query_params.get("search", ""), item["id"], item["doctorName"], item["patientName"])])


@router.get("/consultations/{identifier}")
def detail(identifier: str, user=Depends(care_user), db=Depends(db_session)):
    return consultation_view(db, participant(db, user, identifier), user)


@router.post("/consultations", status_code=201)
def create(values: RequestConsultation, user=Depends(patient), db=Depends(db_session)):
    write_lock(db)
    profile, doctor = visible_doctor(db, values.doctorId)
    if profile.details.get("consultationType") not in {values.consultationType, "Both"}:
        raise HTTPException(422, "This doctor does not offer that consultation type.")
    if values.preferredDate:
        try:
            if date.fromisoformat(values.preferredDate) < clinic_now().date():
                raise ValueError
        except ValueError:
            raise HTTPException(422, "Choose a current or future appointment date.") from None
    if (values.predictionReference or values.symptomSummary) and not values.healthRecordConsent:
        raise HTTPException(422, "Consent is required to share health information.")
    prediction = found(db.scalar(select(Prediction).where(Prediction.id == number(values.predictionReference, "PR"),
                       Prediction.patient_id == user.id))) if values.predictionReference else None
    consent = None
    if values.healthRecordConsent:
        consent = Consent(user_id=user.id, purpose="consultation_sharing", details={"doctor": doctor.username,
                         "includesSymptoms": bool(values.symptomSummary), "includesPrediction": bool(prediction)})
        db.add(consent)
        db.flush()
    row = Consultation(patient_id=user.id, doctor_id=doctor.id, prediction_id=prediction.id if prediction else None,
                       consent_id=consent.id if consent else None,
                       details=values.model_dump(exclude={"doctorId", "predictionReference", "healthRecordConsent"}))
    db.add(row)
    db.flush()
    notify(db, doctor.id, "New consultation request", "consultation")
    audit(db, user, "consultation_requested", reference("CR", row.id))
    db.commit()
    return consultation_view(db, row, user)


@router.post("/consultations/{identifier}/actions/{action}")
@router.post("/consultations/{identifier}/{action}")
def decide(identifier: str, action: str, values: Decision, user=Depends(care_user), db=Depends(db_session)):
    write_lock(db)
    row = participant(db, user, identifier)
    if action not in consultation_actions(row, user):
        raise HTTPException(409, "This consultation transition is unavailable.")
    if action == "decline" and not values.reason:
        raise HTTPException(422, "Enter a reason for declining.")
    if action == "accept" and not eligible_doctor(db, row.doctor_id):
        raise HTTPException(409, "The selected doctor is unavailable.")
    row.status = {"accept": "accepted", "decline": "declined", "cancel": "cancelled", "complete": "completed"}[action]
    if values.reason:
        row.details = {**row.details, "decisionReason": values.reason}
    if action == "accept":
        db.add(Conversation(consultation_id=row.id))
    if action == "cancel":
        for appointment in entries(db, Appointment, Appointment.consultation_id == row.id,
                                   Appointment.status.in_(("requested", "confirmed", "rescheduled"))):
            appointment.status = "cancelled"
            db.add(AppointmentHistory(appointment_id=appointment.id, actor_id=user.id, status="cancelled",
                                      details={"reason": "Consultation cancelled."}))
    notify(db, row.patient_id if user.role == "doctor" else row.doctor_id, "Consultation " + row.status, "consultation")
    audit(db, user, "consultation_" + action, identifier)
    db.commit()
    return consultation_view(db, row, user)
