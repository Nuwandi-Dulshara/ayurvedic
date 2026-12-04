import csv
import subprocess
from contextlib import contextmanager
from io import StringIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from starlette.responses import FileResponse

from app.core.config import settings


PHOTO = ("image/jpeg", "image/png", "image/webp")
DOCUMENT = (*PHOTO, "application/pdf")


def policy(types):
    return {"mimeTypes": list(types), "maxBytes": settings.max_file_bytes}


def sniff(payload):
    if payload.startswith(b"%PDF-"):
        return "application/pdf"
    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if payload.startswith(b"RIFF") and payload[8:12] == b"WEBP":
        return "image/webp"
    return None


def save_upload(upload: UploadFile, types):
    if not isinstance(upload, UploadFile):
        # Starlette creates the multipart object.
        from starlette.datastructures import UploadFile as FormFile
        if not isinstance(upload, FormFile):
            raise HTTPException(422, "A valid file is required.")
    payload = upload.file.read(settings.max_file_bytes + 1)
    if not payload or len(payload) > settings.max_file_bytes:
        raise HTTPException(413, "File is empty or exceeds the upload limit.")
    content_type = sniff(payload)
    if types == ("text/csv",):
        try:
            if "\x00" in payload.decode("utf-8-sig"):
                raise ValueError
            header = next(csv.reader(StringIO(payload.decode("utf-8-sig")), strict=True))
            if len(header) < 2 or not all(item.strip() for item in header):
                raise ValueError
        except (UnicodeError, ValueError, StopIteration, csv.Error):
            raise HTTPException(422, "Upload a UTF-8 CSV with a header.") from None
        content_type = "text/csv"
    if content_type not in types:
        raise HTTPException(422, "File content does not match an allowed type.")
    extensions = {"image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"},
                  "image/webp": {".webp"}, "application/pdf": {".pdf"}, "text/csv": {".csv"}}
    proposed = Path((upload.filename or "").replace("\\", "/")).name
    if Path(proposed).suffix.casefold() not in extensions[content_type]:
        raise HTTPException(422, "The file extension does not match the detected content.")
    if upload.content_type not in {content_type, "application/octet-stream", "application/vnd.ms-excel" if content_type == "text/csv" else content_type}:
        raise HTTPException(422, "The declared file type does not match the detected content.")
    if settings.secure_cookies and not settings.upload_scanner:
        raise HTTPException(503, "File screening is unavailable.")
    base = settings.storage.resolve()
    base.mkdir(parents=True, exist_ok=True)
    key = uuid4().hex
    path = base / key
    with path.open("xb") as stream:
        stream.write(payload)
    if settings.upload_scanner:
        try:
            result = subprocess.run([settings.upload_scanner, str(path)], timeout=20,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            if result.returncode:
                raise HTTPException(422, "The upload did not pass file screening.")
        except (OSError, subprocess.TimeoutExpired):
            path.unlink(missing_ok=True)
            raise HTTPException(503, "File screening is unavailable.") from None
        except HTTPException:
            path.unlink(missing_ok=True)
            raise
    name = proposed[:180]
    name = "".join(character for character in name if character.isprintable())
    return {"key": key, "name": name or "document", "type": content_type, "bytes": len(payload)}


@contextmanager
def uploads():
    saved = []

    def store(upload, types):
        item = save_upload(upload, types)
        saved.append(item)
        return item

    try:
        yield store
    except Exception:
        for item in saved:
            (settings.storage.resolve() / item["key"]).unlink(missing_ok=True)
        raise


def serve(file, *, inline=False):
    key = file["key"]
    if len(key) != 32 or any(char not in "0123456789abcdef" for char in key):
        raise HTTPException(404, "File unavailable.")
    path = settings.storage.resolve() / key
    if not path.is_file() or path.is_symlink():
        raise HTTPException(404, "File unavailable.")
    return FileResponse(path, media_type=file["type"], filename=file["name"],
                        content_disposition_type="inline" if inline else "attachment")
