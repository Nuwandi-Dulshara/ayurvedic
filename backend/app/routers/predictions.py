from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select

from app.core.helpers import audit, entries, found, number, page, reference, search_matches, stamp
from app.database import db_session
from app.models import Assessment, Consent, Prediction, Symptom
from app.schemas.common import Input, Long
from app.security.session import patient
from app.services.model_availability import assessment_availability

router = APIRouter()


class ModelInput(Input):
    Symptoms: Long


class SafetyScreening(Input):
    pregnancyStatus: Literal["Pregnant", "Not Pregnant", "Unsure", "Not Applicable"]


class AssessmentInput(Input):
    modelInput: ModelInput
    safetyScreening: SafetyScreening
    context: dict[str, str | int | None] = Field(default_factory=dict, max_length=25)
    consent: Literal[True]


@router.get("/predictions/schema")
def schema(user=Depends(patient)):
    return {"features": ["Symptoms"], "contextIsModelInput": False, "consentRequired": True}


@router.get("/predictions/availability")
def availability(user=Depends(patient)):
    return assessment_availability()


@router.get("/predictions/symptoms")
@router.get("/public/symptoms")
def symptoms(request: Request, db=Depends(db_session)):
    return page(request, [{"id": row.id, "name": row.name} for row in entries(db, Symptom, Symptom.status == "active")])


def prediction_view(db, prediction):
    assessment = db.get(Assessment, prediction.assessment_id)
    return {"id": reference("PR", prediction.id), "assessmentDate": stamp(assessment.created_at),
            "symptoms": assessment.inputs["modelInput"]["Symptoms"], "status": prediction.status, **prediction.result}


@router.post("/predictions", status_code=201)
@router.post("/patient/predictions", status_code=201)
def assess(values: AssessmentInput, user=Depends(patient), db=Depends(db_session)):
    if any(len(str(value)) > 2500 for value in values.context.values()):
        raise HTTPException(422, "An assessment field exceeds its length limit.")
    consent = Consent(user_id=user.id, purpose="health_assessment", details={"accepted": True})
    db.add(consent)
    db.flush()
    assessment = Assessment(patient_id=user.id, consent_id=consent.id, inputs=values.model_dump(exclude={"consent"}))
    db.add(assessment)
    db.flush()
    prediction = Prediction(assessment_id=assessment.id, patient_id=user.id, status="model_unavailable",
                            result={"safetyScreeningStatus": "unavailable"})
    db.add(prediction)
    db.flush()
    audit(db, user, "assessment_saved_without_inference", reference("PR", prediction.id))
    db.commit()
    return prediction_view(db, prediction)


@router.get("/predictions")
@router.get("/patient/predictions")
def history(request: Request, user=Depends(patient), db=Depends(db_session)):
    query = request.query_params
    return page(request, [view for row in entries(db, Prediction, Prediction.patient_id == user.id)
                          if search_matches(query.get("status", ""), row.status)
                          for view in [prediction_view(db, row)]
                          if search_matches(query.get("search", ""), view["id"], view["symptoms"])
                          and search_matches(query.get("date", ""), view["assessmentDate"])])


@router.get("/predictions/{identifier}")
@router.get("/patient/predictions/{identifier}")
def detail(identifier: str, user=Depends(patient), db=Depends(db_session)):
    return prediction_view(db, found(db.scalar(select(Prediction).where(Prediction.id == number(identifier, "PR"),
                               Prediction.patient_id == user.id))))
