from datetime import date as calendar_date
from math import isfinite

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from app.core.helpers import page, search_matches
from app.database import db_session
from app.models import Availability, User
from app.routers.public import public_results
from app.schemas.common import Input
from app.security.session import patient

router = APIRouter()
WEIGHTS = {"specialization": 40, "availability": 20, "location": 15, "experience": 10,
           "language": 10, "consultation preferences": 5}


class Preferences(Input):
    specialization: str = ""
    date: calendar_date | None = None
    district: str = ""
    city: str = ""
    language: str = ""
    consultationType: str = ""


def available_dates(db, identifier, day):
    user_id = db.scalar(select(User.id).where(User.username == identifier))
    slots = list(db.scalars(select(Availability).where(Availability.doctor_id == user_id)))
    windows = [row for row in slots if row.date == day.isoformat() or (row.date is None and row.weekday == day.strftime("%A"))]
    if not windows:
        return None
    if any(window.status == "blocked" and not window.start for window in windows):
        return 0
    return int(any(window.status == "available" for window in windows))


def rank(db, request, criteria):
    rankings = []
    for row in public_results(db, request):
        factors = {}
        for preference, key, data in (
            ("specialization", "specialization", row.get("specialization")),
            ("location", "district", row.get("district")),
            ("language", "language", row.get("languages")),
        ):
            term = getattr(criteria, key)
            if term and data:
                factors[preference] = int(search_matches(term, data))
        if criteria.city and row.get("city"):
            city = int(search_matches(criteria.city, row["city"]))
            factors["location"] = (factors.get("location", city) + city) / 2
        if criteria.date:
            available = available_dates(db, row["id"], criteria.date)
            if available is not None:
                factors["availability"] = available
        years = row.get("experience")
        if isinstance(years, (int, float)) and isfinite(years):
            factors["experience"] = max(0, min(years, 30)) / 30
        if criteria.consultationType and row.get("consultationType"):
            factors["consultation preferences"] = int(row["consultationType"].casefold() in {"both", criteria.consultationType.casefold()})
        matching = [key for key, score in factors.items() if score > 0 and key != "experience"]
        denominator = sum(WEIGHTS[key] for key in factors)
        score = sum(WEIGHTS[key] * value for key, value in factors.items()) / denominator if denominator else 0
        row["recommendationExplanation"] = (
            "Matches your selected " + ", ".join(matching) + ". " if matching else ""
        ) + "Ranked using available profile factors. This is a discovery preference, not a clinical rating."
        rankings.append((score, row))
    return page(request, [row for _, row in sorted(rankings, key=lambda pair: -pair[0])])


@router.get("/patient/doctor-recommendations")
def recommendations(request: Request, user=Depends(patient), db=Depends(db_session)):
    params = request.query_params
    try:
        criteria = Preferences.model_validate({key: params[key] for key in Preferences.model_fields if params.get(key)})
    except ValueError:
        raise HTTPException(422, "Check the doctor matching preferences.") from None
    return rank(db, request, criteria)


@router.post("/recommendations/doctors")
def recommendations_from_preferences(values: Preferences, request: Request, user=Depends(patient), db=Depends(db_session)):
    return rank(db, request, values)
