import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy import func, or_, select, update
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.files import DOCUMENT, policy, serve, uploads
from app.core.helpers import audit, entries, found, notify, number, page, reference, search_matches, stamp, write_lock
from app.database import SessionLocal, db_session
from app.models import Attachment, Consultation, Conversation, Message, User, now
from app.routers.consultations import care_actor, care_user, eligible_doctor
from app.schemas.common import Input, Long
from app.security.session import session_for

router = APIRouter()


class NewMessage(Input):
    text: Long


def conversation(db, user, identifier):
    row = found(db.get(Conversation, number(identifier)))
    consultation = db.get(Consultation, row.consultation_id)
    if user.id not in (consultation.doctor_id, consultation.patient_id) or consultation.status not in {"accepted", "completed"}:
        raise HTTPException(404, "Conversation unavailable.")
    return row, consultation


def message_view(db, row):
    return {"id": row.id, "text": row.text, "sentAt": stamp(row.created_at), "senderName": db.get(User, row.sender_id).full_name,
            "readAt": stamp(row.read_at) if row.read_at else None,
            "attachments": [{"id": item.id, "name": item.file["name"]} for item in entries(db, Attachment, Attachment.message_id == row.id)]}


def conversation_view(db, user, row, consultation, expanded=False):
    predicate = Message.conversation_id == row.id
    query = select(Message).where(predicate).order_by(Message.id.desc())
    recent = list(db.scalars(query.limit(50 if expanded else 1)))
    count = db.scalar(select(func.count()).select_from(Message).where(predicate, Message.sender_id != user.id, Message.read_at.is_(None)))
    partner = consultation.patient_id if user.role == "doctor" else consultation.doctor_id
    return {"id": row.id, "participantName": db.get(User, partner).full_name,
            "consultationReference": reference("CR", consultation.id), "consultationStatus": consultation.status,
            "lastMessage": recent[0].text if recent else "", "unreadCount": count,
            "permissions": ["message"] if consultation.status == "accepted" and eligible_doctor(db, consultation.doctor_id) else [],
            **({"uploadPolicy": policy(DOCUMENT), "messages": [message_view(db, item) for item in reversed(recent)]} if expanded else {})}


@router.get("/conversations")
def conversations(request: Request, user=Depends(care_user), db=Depends(db_session)):
    matches = db.execute(select(Conversation, Consultation).join(Consultation).where(
        or_(Consultation.doctor_id == user.id, Consultation.patient_id == user.id), Consultation.status.in_(("accepted", "completed"))))
    return page(request, [item for row, consultation in matches for item in [conversation_view(db, user, row, consultation)]
                          if search_matches(request.query_params.get("search", ""), item["participantName"])])


@router.get("/conversations/{identifier}")
def detail(identifier: str, user=Depends(care_user), db=Depends(db_session)):
    return conversation_view(db, user, *conversation(db, user, identifier), expanded=True)


@router.get("/conversations/{identifier}/messages")
def history(identifier: str, request: Request, user=Depends(care_user), db=Depends(db_session)):
    row, _ = conversation(db, user, identifier)
    return page(request, [message_view(db, item) for item in entries(db, Message, Message.conversation_id == row.id)])


def store_message(db, user, identifier, text, files=()):
    write_lock(db)
    row, consultation = conversation(db, user, identifier)
    if consultation.status != "accepted" or not eligible_doctor(db, consultation.doctor_id):
        raise HTTPException(403, "Sending requires an accepted consultation and an eligible doctor.")
    with uploads() as save:
        message = Message(conversation_id=row.id, sender_id=user.id, text=text)
        db.add(message)
        db.flush()
        for file in files:
            db.add(Attachment(message_id=message.id, file=save(file, DOCUMENT)))
        notify(db, consultation.patient_id if user.role == "doctor" else consultation.doctor_id, "New consultation message", "message")
        db.commit()
    return message_view(db, message)


@router.post("/conversations/{identifier}/messages", status_code=201)
@router.post("/conversations/{identifier}/attachments", status_code=201)
async def send(identifier: str, request: Request, user=Depends(care_user), db=Depends(db_session)):
    try:
        if request.headers.get("content-type", "").startswith("multipart/"):
            async with request.form(max_files=4, max_fields=3) as data:
                files = data.getlist("attachment")
                text = data.get("text", "")
                if not text.strip() and not files:
                    raise HTTPException(422, "Enter a message or select an attachment.")
                message = NewMessage(text=text or "Attachment")
                return await run_in_threadpool(store_message, db, user, identifier, message.text, files)
        message = NewMessage.model_validate(await request.json())
        return await run_in_threadpool(store_message, db, user, identifier, message.text)
    except (ValidationError, ValueError):
        raise HTTPException(422, "Check the message content.") from None


@router.post("/conversations/{identifier}/read")
def mark_read(identifier: str, user=Depends(care_user), db=Depends(db_session)):
    row, _ = conversation(db, user, identifier)
    db.execute(update(Message).where(Message.conversation_id == row.id, Message.sender_id != user.id,
                                     Message.read_at.is_(None)).values(read_at=now()))
    db.commit()
    return {"status": "read"}


@router.get("/conversations/{identifier}/attachments/{attachment_id}")
def download(identifier: str, attachment_id: int, user=Depends(care_user), db=Depends(db_session)):
    row, _ = conversation(db, user, identifier)
    attachment = found(db.scalar(select(Attachment).join(Message).where(Attachment.id == attachment_id,
                                  Message.conversation_id == row.id)))
    response = serve(attachment.file)
    audit(db, user, "message_attachment_access", attachment.id)
    db.commit()
    return response


def socket_marker(socket, identifier):
    with SessionLocal() as db:
        session = session_for(db, socket)
        user = db.get(User, session.user_id) if session else None
        if not user or user.status != "active":
            raise HTTPException(401)
        care_actor(user, db)
        row, _ = conversation(db, user, identifier)
        return tuple(db.execute(select(func.max(Message.id), func.max(Message.read_at))
                     .where(Message.conversation_id == row.id)).one())


@router.websocket("/conversations/{identifier}/ws")
async def stream(socket: WebSocket, identifier: str):
    allowed = set(settings.frontend_origins)
    if socket.headers.get("origin") not in allowed:
        await socket.close(code=1008)
        return
    try:
        marker = await run_in_threadpool(socket_marker, socket, identifier)
    except HTTPException:
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        while True:
            try:
                event = await asyncio.wait_for(socket.receive(), 1)
                if event["type"] == "websocket.disconnect":
                    break
                await socket.close(code=1008)
                break
            except TimeoutError:
                current = await run_in_threadpool(socket_marker, socket, identifier)
                if current != marker:
                    await socket.send_json({"type": "conversation_updated"})
                    marker = current
    except WebSocketDisconnect:
        pass
    except HTTPException:
        await socket.close(code=1008)
