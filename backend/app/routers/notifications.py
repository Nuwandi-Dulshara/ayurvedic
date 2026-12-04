import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select, update
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.helpers import entries, found, number, page, stamp
from app.database import SessionLocal, db_session
from app.models import Notification, User, now
from app.security.session import session_for, user_required

router = APIRouter()


def view(row):
    return {"id": row.id, "title": row.title, "type": row.category, "date": stamp(row.created_at),
            "status": "Read" if row.read_at else "Unread", "permissions": [] if row.read_at else ["read"]}


@router.get("/notifications")
def notifications(request: Request, user=Depends(user_required), db=Depends(db_session)):
    rows = entries(db, Notification, Notification.user_id == user.id)
    only_unread = request.query_params.get("status", "").lower() == "unread"
    return {**page(request, [view(row) for row in rows if not only_unread or not row.read_at]),
            "permissions": ["readAll"] if any(not row.read_at for row in rows) else []}


@router.get("/notifications/unread-count")
def unread(user=Depends(user_required), db=Depends(db_session)):
    return {"count": len(entries(db, Notification, Notification.user_id == user.id, Notification.read_at.is_(None)))}


@router.post("/notifications/read-all")
def all_read(user=Depends(user_required), db=Depends(db_session)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=now()))
    db.commit()
    return {"status": "read"}


@router.get("/notifications/{identifier}")
def details(identifier: str, user=Depends(user_required), db=Depends(db_session)):
    return view(found(db.scalar(select(Notification).where(Notification.id == number(identifier), Notification.user_id == user.id))))


@router.patch("/notifications/{identifier}/read")
@router.post("/notifications/{identifier}/actions/read")
def mark_read(identifier: str, user=Depends(user_required), db=Depends(db_session)):
    row = found(db.scalar(select(Notification).where(Notification.id == number(identifier), Notification.user_id == user.id)))
    row.read_at = row.read_at or now()
    db.commit()
    return view(row)


def marker(socket):
    with SessionLocal() as db:
        session = session_for(db, socket)
        user = db.get(User, session.user_id) if session else None
        if not user or user.status != "active":
            raise HTTPException(401)
        return tuple(db.execute(select(func.max(Notification.id), func.max(Notification.read_at))
                                .where(Notification.user_id == user.id)).one())


@router.websocket("/notifications/ws")
async def stream(socket: WebSocket):
    if socket.headers.get("origin") not in settings.frontend_origins:
        await socket.close(code=1008)
        return
    try:
        previous = await run_in_threadpool(marker, socket)
    except HTTPException:
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        while True:
            try:
                event = await asyncio.wait_for(socket.receive(), 1)
                if event["type"] == "websocket.disconnect":
                    return
                await socket.close(code=1008)
                return
            except TimeoutError:
                current = await run_in_threadpool(marker, socket)
                if current != previous:
                    await socket.send_json({"type": "notifications_updated"})
                    previous = current
    except WebSocketDisconnect:
        pass
    except HTTPException:
        await socket.close(code=1008)
