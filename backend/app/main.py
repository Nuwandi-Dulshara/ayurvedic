import logging
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.responses import JSONResponse

from app.core.config import settings
from app.database import engine
from app.services.model_availability import assessment_availability


log = logging.getLogger("ayurgenix")
PREFIX = "/api/v1"
app = FastAPI(title="AyurGenix AI", docs_url=PREFIX + "/docs", openapi_url=PREFIX + "/openapi.json", redoc_url=None)


@app.middleware("http")
async def protect_requests(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in settings.frontend_origins:
        return JSONResponse({"message": "Request origin is not allowed."}, 403)
    raw_length = request.headers.get("content-length")
    if raw_length:
        try:
            if int(raw_length) > settings.max_request_bytes:
                return JSONResponse({"message": "Request exceeds the size limit."}, 413)
        except ValueError:
            return JSONResponse({"message": "Invalid request length."}, 400)
    receive = request.receive
    total = 0

    async def limited_receive():
        nonlocal total
        message = await receive()
        total += len(message.get("body", b""))
        if total > settings.max_request_bytes:
            raise HTTPException(413, "Request exceeds the size limit.")
        return message

    request._receive = limited_receive
    try:
        response = await call_next(request)
    except HTTPException as exc:
        response = JSONResponse({"message": exc.detail}, exc.status_code, headers=exc.headers)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    if settings.secure_cookies:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


app.add_middleware(CORSMiddleware, allow_origins=settings.frontend_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "DELETE"],
                   allow_headers=["Content-Type", "X-XSRF-TOKEN"])


@app.exception_handler(HTTPException)
async def http_error(_request, exc):
    return JSONResponse({"message": exc.detail}, exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(_request, exc):
    return JSONResponse({"message": "Check the submitted fields.", "fields": [
        {"field": ".".join(map(str, error["loc"])), "type": error["type"]} for error in exc.errors()
    ]}, 422)


@app.exception_handler(IntegrityError)
async def integrity_error(_request, _exc):
    return JSONResponse({"message": "The operation conflicts with an existing record."}, 409)


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    route = request.scope.get("route")
    log.error("request_failed method=%s route=%s error_type=%s", request.method, getattr(route, "path", "unknown"), type(exc).__name__)
    return JSONResponse({"message": "The service could not complete the request."}, 500)


@app.get(PREFIX + "/health")
def health():
    return {"status": "ok"}


@app.get(PREFIX + "/readiness")
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT id FROM users LIMIT 1"))
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable", "database": "unavailable", "prediction": "unavailable"}, 503)
    model = assessment_availability()
    return {"status": "ready", "database": "ready", "prediction": "available" if model["available"] else "unavailable"}

from app.routers import public

app.include_router(public.router, prefix=PREFIX)

from app.routers import auth

app.include_router(auth.router, prefix=PREFIX)

from app.routers import verification

app.include_router(verification.router, prefix=PREFIX)

from app.routers import patients, predictions, recommendations

for router in (patients.router, predictions.router, recommendations.router):
    app.include_router(router, prefix=PREFIX)

from app.routers import doctors

app.include_router(doctors.router, prefix=PREFIX)

from app.routers import appointments, consultations, messages, notifications

for router in (consultations.router, appointments.router, messages.router, notifications.router):
    app.include_router(router, prefix=PREFIX)

from app.routers import admin

app.include_router(admin.router, prefix=PREFIX)
