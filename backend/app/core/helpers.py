import math
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import HTTPException, Request
from sqlalchemy import select

from app.models import Audit, Notification


def clinic_now():
    return datetime.now(ZoneInfo("Asia/Colombo")).replace(tzinfo=None)


def reference(prefix, number):
    return f"{prefix}-{number:04d}"


def number(value, prefix=None):
    value = str(value)
    if prefix and value.startswith(prefix + "-"):
        value = value[len(prefix) + 1:]
    if not re.fullmatch(r"[0-9]{1,12}", value) or int(value) < 1:
        raise HTTPException(404, "Record not found.")
    return int(value)


def found(value):
    if value is None:
        raise HTTPException(404, "Record not found.")
    return value


def audit(db, actor, action, resource):
    db.add(Audit(user_id=actor.id if actor else None, action=action, resource=str(resource)))


def notify(db, user_id, title, category):
    db.add(Notification(user_id=user_id, title=title, category=category))


def page(request: Request, rows):
    try:
        current = max(1, min(100000, int(request.query_params.get("page", "1"))))
        size = max(1, min(100, int(request.query_params.get("limit", "20"))))
    except ValueError:
        raise HTTPException(422, "Invalid pagination parameters.") from None
    return {"items": rows[(current - 1) * size:current * size], "totalPages": math.ceil(len(rows) / size), "total": len(rows)}


def entries(db, model, *predicates):
    return list(db.scalars(select(model).where(*predicates).order_by(model.id.desc())))


def search_matches(query, *fields):
    needle = query.strip().casefold()
    return not needle or any(needle in str(value or "").casefold() for value in fields)


def stamp(value):
    return value.isoformat(timespec="seconds") + "Z"


def write_lock(db):
    # SQLite serializes check-and-write operations for availability and state transitions.
    connection = db.connection()
    raw = connection.connection.driver_connection
    if not raw.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
