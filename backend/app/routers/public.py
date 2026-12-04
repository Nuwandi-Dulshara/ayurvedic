from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import EmailStr
from sqlalchemy import select

from app.core.files import DOCUMENT, PHOTO, policy, serve
from app.core.helpers import clinic_now, entries, found, number, page, search_matches
from app.database import db_session
from app.models import Availability, Doctor, DoctorDocument, DoctorLanguage, DoctorQualification, Enquiry, Specialty, User
from app.schemas.common import Input, Long, Short
from app.security.session import rate_limit

router = APIRouter()


class Contact(Input):
    fullName: Short
    email: EmailStr
    subject: Short
    message: Long


def visible_doctors(db):
    return list(db.execute(select(Doctor, User).join(User, Doctor.user_id == User.id)
                           .where(Doctor.verification_status == "approved", User.status == "active")))


def doctor_public(db, doctor, user, request):
    details = doctor.details
    photo = db.scalar(select(DoctorDocument).where(DoctorDocument.doctor_id == doctor.id, DoctorDocument.kind == "profilePhoto")
                      .order_by(DoctorDocument.id.desc()).limit(1))
    return {"id": user.username, "fullName": user.full_name, "verified": True, "verificationStatus": "approved",
            "specialization": details.get("specializations"), "experience": details.get("yearsOfExperience"),
            "qualifications": [row.details for row in entries(db, DoctorQualification, DoctorQualification.doctor_id == doctor.id)],
            "languages": [row.name for row in entries(db, DoctorLanguage, DoctorLanguage.doctor_id == doctor.id)],
            "district": doctor.district, "city": doctor.city,
            "clinicName": details.get("clinicName"), "clinicAddress": details.get("clinicAddress"),
            "consultationType": details.get("consultationType"), "consultationFee": details.get("consultationFee"),
            "registrationNumber": doctor.registration_number, "registeringAuthority": details.get("registeringAuthority"),
            "availability": details.get("availableDays"),
            "photoUrl": str(request.url_for("approved_photo", doctor_id=user.username)) if photo else None}


def public_results(db, request):
    criteria = request.query_params
    matches = []
    try:
        fee = float(criteria["consultationFee"]) if criteria.get("consultationFee") else None
    except ValueError:
        raise HTTPException(422, "Enter a valid maximum fee.") from None
    for doctor, user in visible_doctors(db):
        row = doctor_public(db, doctor, user, request)
        if not search_matches(criteria.get("search", ""), row["fullName"]):
            continue
        if not all(search_matches(criteria.get(field, ""), row[key]) for field, key in
                   (("specialization", "specialization"), ("district", "district"), ("city", "city"),
                    ("language", "languages"), ("availability", "availability"))):
            continue
        consultation = criteria.get("consultationType", "").casefold()
        if consultation and str(row["consultationType"]).casefold() not in {consultation, "both"}:
            continue
        if fee is not None and (row["consultationFee"] is None or row["consultationFee"] > fee):
            continue
        matches.append(row)
    keys = {"name": lambda row: row["fullName"].casefold(), "fee": lambda row: row["consultationFee"] or 0,
            "experience": lambda row: -(row["experience"] or 0)}
    return sorted(matches, key=keys.get(criteria.get("sort"), keys["name"]))


def visible_doctor(db, identifier):
    query = select(Doctor, User).join(User, Doctor.user_id == User.id).where(
        Doctor.verification_status == "approved", User.status == "active")
    query = query.where(User.username == identifier.upper()) if identifier.upper().startswith("D-") else query.where(User.id == number(identifier))
    return found(db.execute(query).one_or_none())


@router.get("/doctors")
@router.get("/public/doctors")
def list_doctors(request: Request, db=Depends(db_session)):
    return page(request, public_results(db, request))


@router.get("/doctors/{doctor_id}")
@router.get("/public/doctors/{doctor_id}")
def detail(doctor_id: str, request: Request, db=Depends(db_session)):
    return doctor_public(db, *visible_doctor(db, doctor_id), request)


@router.get("/public/doctors/{doctor_id}/photo", name="approved_photo")
def photo(doctor_id: str, db=Depends(db_session)):
    doctor, _ = visible_doctor(db, doctor_id)
    document = found(db.scalar(select(DoctorDocument).where(DoctorDocument.doctor_id == doctor.id,
                               DoctorDocument.kind == "profilePhoto").order_by(DoctorDocument.id.desc()).limit(1)))
    return serve(document.file, inline=True)


@router.get("/doctors/{doctor_id}/availability")
def availability(doctor_id: str, request: Request, db=Depends(db_session)):
    _, user = visible_doctor(db, doctor_id)
    records = entries(db, Availability, Availability.doctor_id == user.id, Availability.status == "available")
    return page(request, [{"id": item.id, "date": item.date, "weekday": item.weekday, "startTime": item.start,
                           "endTime": item.end, "consultationType": item.consultation_type}
                          for item in records if not item.date or item.date >= clinic_now().date().isoformat()])


@router.get("/specializations")
def specializations(request: Request, db=Depends(db_session)):
    return page(request, [{"id": row.id, "name": row.name} for row in entries(db, Specialty, Specialty.status == "active")])


@router.get("/configuration/uploads")
def upload_policy():
    return {"photo": policy(PHOTO), "document": policy(DOCUMENT)}


@router.post("/contact", status_code=201)
def contact(values: Contact, request: Request, db=Depends(db_session)):
    rate_limit.check(request, "contact", 8, 600)
    record = Enquiry(full_name=values.fullName, email=values.email.casefold(), subject=values.subject, message=values.message)
    db.add(record)
    db.commit()
    return {"id": record.id, "status": record.status}
