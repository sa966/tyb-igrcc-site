import os
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from oguild.response import Error, Ok
from src.utils.response import OkList

from src import Database, get_db
from src.core.auth import auth
from src.services.media import media_service
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

media = APIRouter()

# Only management (staff/admin) uploads through this generic endpoint (e.g.
# tournament sponsor logos); player flows use their own scoped endpoints
# (/accounts/me/avatar/, /accounts/gallery/upload/).
MEDIA_UPLOAD_ROLES = ["admin", "staff"]
MEDIA_UPLOAD_MAX_BYTES = 10 * 1024 * 1024
MEDIA_UPLOAD_MAX_FILES = 10
# extension -> accepted content signatures (mime detected from magic bytes).
# SVG is deliberately excluded: it is served from a public bucket and can
# carry script.
_ALLOWED_UPLOAD_TYPES = {
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
    "png": {"image/png"},
    "gif": {"image/gif"},
    "webp": {"image/webp"},
    "pdf": {"application/pdf"},
}


def _detect_upload_mime(header: bytes) -> Optional[str]:
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    if header.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def validate_media_upload(file) -> None:
    """Reject anything that is not a real image/PDF within the size cap.

    Checks the extension, the magic bytes, and the byte size (by reading the
    spooled file) so a renamed HTML/SVG/executable can't be stored publicly.
    """
    name = getattr(file, "filename", None) or ""
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    allowed = _ALLOWED_UPLOAD_TYPES.get(ext)
    if not allowed:
        raise Error("Only image (jpg, png, gif, webp) or PDF files are allowed", 400)

    fileobj = getattr(file, "file", None)
    if fileobj is None:
        raise Error("Invalid upload", 400)
    try:
        fileobj.seek(0)
        header = fileobj.read(32) or b""
        fileobj.seek(0, os.SEEK_END)
        size = fileobj.tell()
        fileobj.seek(0)
    except Exception:
        raise Error("Invalid upload", 400)

    if size <= 0:
        raise Error("File is empty", 400)
    if size > MEDIA_UPLOAD_MAX_BYTES:
        raise Error(
            f"File exceeds max upload size of {MEDIA_UPLOAD_MAX_BYTES // (1024 * 1024)}MB",
            400,
        )
    if _detect_upload_mime(header) not in allowed:
        raise Error("File content does not match its type", 400)


@media.post("/upload/")
async def upload_media(
    request: Request,
    files: list[UploadFile] = File(...),
    alt_text: Optional[str] = Form(None),
    caption: Optional[str] = Form(None),
    db: Database = Depends(get_db),
):
    current_user = serialize_request(getattr(request.state, "current_user", None) or {})
    require_access(current_user, ['club_news', 'tournaments', 'broadcasts', 'legal_pages', 'memberships'], MANAGE)

    if not files:
        raise Error("At least one file is required", 400)
    if len(files) > MEDIA_UPLOAD_MAX_FILES:
        raise Error(f"At most {MEDIA_UPLOAD_MAX_FILES} files per upload", 400)
    for f in files:
        validate_media_upload(f)

    # Object keys are random (uuid4) in media_service; the original file
    # name is only kept as metadata.
    created_list = await media_service.save_uploads(
        files,
        alt_text=alt_text,
        caption=caption,
        save_to_db=True,
        db=db,
        uploaded_by=current_user.get("sub"),
    )
    return OkList(data=serialize_response(created_list))
