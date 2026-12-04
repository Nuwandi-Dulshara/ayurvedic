import json
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy import delete, select, update

from app.core.config import settings
from app.core.files import DOCUMENT, PHOTO, uploads
from app.core.helpers import audit, entries, found, reference, stamp, write_lock
from app.database import db_session
from app.models import Consent, Doctor, DoctorDocument, DoctorLanguage, DoctorQualification, DoctorSpecialty, Patient, ResetToken, Specialty, User, UserSession, Verification, now
from app.schemas.auth import DoctorRegistration, Forgot, Login, PasswordChange, PatientRegistration, Reset
from app.security.session import CSRF, SID, check_secret, digest, doctor_for, dummy_hash, hasher, issue_session, rate_limit, session_for, user_required

router = APIRouter()

DOCUMENT_TYPES = {"profilePhoto": PHOTO, "registrationCertificate": DOCUMENT,
                  "qualificationCertificates": DOCUMENT, "identityDocument": DOCUMENT, "supportingDocuments": DOCUMENT}


def create_user(db, role, name, email, password):
    user = User(role=role, full_name=name, email=email.casefold(), password_hash=hasher.hash(password))
    db.add(user)
    db.flush()
    user.username = reference({"patient": "P", "doctor": "D", "admin": "A"}[role], user.id)
    return user


def user_view(db, user):
    doctor = doctor_for(db, user) if user.role == "doctor" else None
    return {"username": user.username, "fullName": user.full_name, "role": user.role,
            "accountStatus": user.status, "verificationStatus": doctor.verification_status if doctor else None}


@router.post("/auth/register/patient", status_code=201)
def register_patient(values: PatientRegistration, request: Request, db=Depends(db_session)):
    rate_limit.check(request, "register", 15, 600)
    data = values.model_dump(mode="json", exclude={"fullName", "email", "password", "consent"})
    user = create_user(db, "patient", values.fullName, values.email, values.password)
    db.add(Patient(user_id=user.id, details=data))
    db.add(Consent(user_id=user.id, purpose="terms_privacy", details={"accepted": True}))
    audit(db, user, "registered", user.username)
    db.commit()
    return {"username": user.username}


def validate_doctor_form(form):
    values = {key: value for key, value in form.items() if key not in DOCUMENT_TYPES}
    try:
        values["qualifications"] = json.loads(values.get("qualifications", "[]"))
        for key in ("consent", "declaration"):
            values[key] = values.get(key) == "true"
        return DoctorRegistration.model_validate(values)
    except (ValueError, TypeError, ValidationError):
        raise HTTPException(422, "Check the professional registration fields.") from None


@router.post("/auth/register/doctor", status_code=201)
async def register_doctor(request: Request, db=Depends(db_session)):
    from starlette.concurrency import run_in_threadpool
    rate_limit.check(request, "register", 15, 600)
    async with request.form(max_files=24, max_fields=40) as form:
        return await run_in_threadpool(store_doctor, form, db)


def store_doctor(form, db):
    values = validate_doctor_form(form)
    for key in DOCUMENT_TYPES.keys() - {"supportingDocuments"}:
        if not form.getlist(key):
            raise HTTPException(422, "Required professional documents are missing.")
    with uploads() as store:
        files = [(key, store(upload, types)) for key, types in DOCUMENT_TYPES.items() for upload in form.getlist(key)]
        data = values.model_dump(mode="json", exclude={"fullName", "email", "password", "consent", "declaration",
                                                      "qualifications", "registrationNumber", "identityNumber", "district", "city"})
        write_lock(db)
        user = create_user(db, "doctor", values.fullName, values.email, values.password)
        doctor = Doctor(user_id=user.id, registration_number=values.registrationNumber.upper(),
                        identity_number=values.identityNumber.upper(), district=values.district, city=values.city, details=data)
        db.add(doctor)
        db.flush()
        for qualification in values.qualifications:
            db.add(DoctorQualification(doctor_id=doctor.id, details=qualification.model_dump()))
        for name in {part.strip() for part in values.languages.split(",") if part.strip()}:
            db.add(DoctorLanguage(doctor_id=doctor.id, name=name))
        for name in {part.strip() for part in values.specializations.split(",") if part.strip()}:
            specialty = db.scalar(select(Specialty).where(Specialty.name == name, Specialty.status == "active"))
            if specialty:
                db.add(DoctorSpecialty(doctor_id=doctor.id, specialization_id=specialty.id))
        for key, file in files:
            db.add(DoctorDocument(doctor_id=doctor.id, kind=key, file=file))
        db.add(Verification(doctor_id=doctor.id, status="pending"))
        db.add(Consent(user_id=user.id, purpose="terms_privacy_and_declaration", details={"accepted": True}))
        audit(db, user, "doctor_registered", user.username)
        db.commit()
    return {"username": user.username, "verificationStatus": doctor.verification_status,
            "instructions": "Sign in to review your verification status and any document requests."}


@router.post("/auth/login")
def login(values: Login, request: Request, response: Response, db=Depends(db_session)):
    rate_limit.check(request, "login", 30, 600)
    user = db.scalar(select(User).where(User.username == values.username.upper()))
    if not check_secret(user.password_hash if user else dummy_hash, values.password) or not user or user.status != "active":
        raise HTTPException(401, "Invalid credentials or account unavailable.")
    previous = session_for(db, request)
    if previous:
        db.delete(previous)
    issue_session(db, response, user, values.rememberMe)
    audit(db, user, "login", user.username)
    db.commit()
    return {"user": user_view(db, user)}


@router.get("/auth/me")
def current(user=Depends(user_required), db=Depends(db_session)):
    return {"user": user_view(db, user)}


@router.get("/auth/session")
def session_status(request: Request, db=Depends(db_session)):
    session = session_for(db, request)
    user = db.get(User, session.user_id) if session else None
    return {"user": user_view(db, user) if user and user.status == "active" else None}


@router.post("/auth/logout")
def logout(request: Request, response: Response, user=Depends(user_required), db=Depends(db_session)):
    db.delete(session_for(db, request))
    audit(db, user, "logout", user.username)
    db.commit()
    for name in (SID, CSRF):
        response.delete_cookie(name, secure=settings.secure_cookies, httponly=name == SID, samesite="lax")
    return {"status": "signed_out"}


@router.post("/auth/forgot-password")
def forgot(values: Forgot, request: Request, db=Depends(db_session)):
    rate_limit.check(request, "recovery", 8, 900)
    if not settings.smtp_host or not settings.smtp_from:
        raise HTTPException(503, "Password recovery email is not configured.")
    user = db.scalar(select(User).where(User.email == values.email.casefold(), User.status == "active"))
    if user:
        raw = secrets.token_urlsafe(32)
        db.add(ResetToken(user_id=user.id, token_hash=digest(raw), expires_at=now() + timedelta(minutes=30)))
        message = EmailMessage()
        message["From"] = settings.smtp_from
        message["To"] = user.email
        message["Subject"] = "AyurGenix AI password reset"
        message.set_content("Reset your password: " + settings.frontend_url.rstrip("/") + "/reset-password?" + urlencode({"token": raw}))
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if settings.smtp_username:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException):
            raise HTTPException(503, "Password recovery email is unavailable.") from None
        db.commit()
    return {"message": "If that account is eligible, reset instructions will be sent."}


@router.post("/auth/reset-password")
def reset(values: Reset, request: Request, db=Depends(db_session)):
    rate_limit.check(request, "reset", 15, 900)
    write_lock(db)
    token = db.scalar(select(ResetToken).where(ResetToken.token_hash == digest(values.token),
                      ResetToken.expires_at > now(), ResetToken.used.is_(False)))
    user = db.get(User, token.user_id) if token else None
    if not user or user.status != "active":
        raise HTTPException(400, "This reset link is invalid or expired.")
    user.password_hash = hasher.hash(values.password)
    db.execute(update(ResetToken).where(ResetToken.user_id == user.id).values(used=True))
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    audit(db, user, "password_reset", user.username)
    db.commit()
    return {"status": "password_changed"}


@router.post("/auth/change-password")
@router.patch("/account/password")
def change_password(values: PasswordChange, request: Request, user=Depends(user_required), db=Depends(db_session)):
    rate_limit.check(request, "change-password", 10, 600)
    if not check_secret(user.password_hash, values.currentPassword):
        raise HTTPException(422, "Current password is incorrect.")
    user.password_hash = hasher.hash(values.newPassword)
    active = session_for(db, request)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != active.id))
    audit(db, user, "password_changed", user.username)
    db.commit()
    return {"status": "password_changed"}


@router.get("/account/sessions")
def sessions(request: Request, user=Depends(user_required), db=Depends(db_session)):
    current = session_for(db, request)
    return {"items": [{"id": row.id, "createdAt": stamp(row.created_at), "expiresAt": stamp(row.expires_at),
                       "current": current.id == row.id}
                      for row in entries(db, UserSession, UserSession.user_id == user.id, UserSession.expires_at > now())]}


@router.delete("/account/sessions/{identifier}")
def revoke_session(identifier: int, request: Request, user=Depends(user_required), db=Depends(db_session)):
    row = found(db.scalar(select(UserSession).where(UserSession.id == identifier, UserSession.user_id == user.id)))
    if row.id == session_for(db, request).id:
        raise HTTPException(409, "Use Logout to end the current session.")
    db.delete(row)
    audit(db, user, "session_revoked", user.username)
    db.commit()
    return {"status": "revoked"}
