import hashlib
import hmac
import secrets
from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select

from app.core.config import settings
from app.database import db_session
from app.models import Doctor, User, UserSession, now


SID = "ayur_session"
CSRF = "XSRF-TOKEN"
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe())


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def check_secret(stored_hash, password):
    try:
        return hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError):
        return False


def session_for(db, request):
    token = request.cookies.get(SID)
    if not token:
        return None
    return db.scalar(select(UserSession).where(UserSession.token_hash == digest(token), UserSession.expires_at > now()))


def doctor_for(db, user):
    return db.scalar(select(Doctor).where(Doctor.user_id == user.id))


def issue_session(db, response: Response, user, remembered):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    duration = timedelta(days=14) if remembered else timedelta(hours=10)
    db.add(UserSession(user_id=user.id, token_hash=digest(token), csrf_hash=digest(csrf), expires_at=now() + duration))
    age = int(duration.total_seconds()) if remembered else None
    response.set_cookie(SID, token, max_age=age, secure=settings.secure_cookies, httponly=True, samesite="lax")
    response.set_cookie(CSRF, csrf, max_age=age, secure=settings.secure_cookies, httponly=False, samesite="lax")


def user_required(request: Request, db=Depends(db_session)):
    session = session_for(db, request)
    if session is None:
        raise HTTPException(401, "Sign in to continue.")
    user = db.get(User, session.user_id)
    if user is None or user.status != "active":
        raise HTTPException(401, "This session is no longer active.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        header = request.headers.get("X-XSRF-TOKEN", "")
        if not header or not hmac.compare_digest(digest(header), session.csrf_hash):
            raise HTTPException(403, "Invalid request security token.")
    return user


def role_required(role, approved=False):
    def require(user=Depends(user_required), db=Depends(db_session)):
        if user.role != role:
            raise HTTPException(403, "This operation is unavailable for your account role.")
        if approved:
            doctor = doctor_for(db, user)
            if not doctor or doctor.verification_status != "approved":
                raise HTTPException(403, "Doctor verification is required.")
        return user
    return require


patient = role_required("patient")
doctor = role_required("doctor")
verified_doctor = role_required("doctor", approved=True)
admin = role_required("admin")


class RateLimit:
    def __init__(self):
        self.events = defaultdict(deque)
        self.lock = Lock()

    def check(self, request, scope, maximum, seconds):
        key = (scope, request.client.host if request.client else "unknown")
        timestamp = monotonic()
        with self.lock:
            if len(self.events) >= 4096:
                for old_key, queue in list(self.events.items()):
                    if not queue or timestamp - queue[-1] > 3600:
                        del self.events[old_key]
                if key not in self.events and len(self.events) >= 4096:
                    raise HTTPException(429, "Too many requests. Try again later.")
            queue = self.events[key]
            while queue and timestamp - queue[0] >= seconds:
                queue.popleft()
            if len(queue) >= maximum:
                raise HTTPException(429, "Too many requests. Try again later.", headers={"Retry-After": str(seconds)})
            queue.append(timestamp)


rate_limit = RateLimit()
