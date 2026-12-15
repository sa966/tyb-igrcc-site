"""
Tests for media module.
"""

from unittest.mock import AsyncMock, Mock, patch
import io

import pytest
from fastapi import UploadFile
from oguild.response import Error

from src.services.media import MediaService

pytestmark = pytest.mark.asyncio


JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF_BYTES = b"%PDF-1.4\n" + b"\x00" * 64


def _upload(name: str, data: bytes):
    f = Mock(spec=UploadFile)
    f.filename = name
    f.file = io.BytesIO(data)
    return f


def _staff_request():
    req = Mock()
    req.state = Mock()
    req.state.current_user = {"sub": "staff-1", "account_type": "staff"}
    return req


def _golfer_request():
    req = Mock()
    req.state = Mock()
    req.state.current_user = {"sub": "golfer-1", "account_type": "golfer"}
    return req


def _saved(name="photo.jpg", **extra):
    return [{"id": "m1", "file_url": f"https://example.com/{name}", "filename": name, **extra}]


async def test_upload_media_endpoint_smoke(mock_db):
    from src.modules.media.router import upload_media

    with patch("src.modules.media.router.media_service") as mock_media:
        mock_media.save_uploads = AsyncMock(return_value=_saved())
        result = await upload_media(
            _staff_request(), files=[_upload("test.jpg", JPEG_BYTES)],
            alt_text=None, caption=None, db=mock_db,
        )
        assert result is not None
        mock_media.save_uploads.assert_called_once()
        kwargs = mock_media.save_uploads.call_args[1]
        assert kwargs.get("save_to_db") is True
        assert kwargs.get("db") == mock_db
        assert kwargs.get("uploaded_by") == "staff-1"


async def test_upload_media_multiple_files_and_metadata(mock_db):
    from src.modules.media.router import upload_media

    with patch("src.modules.media.router.media_service") as mock_media:
        mock_media.save_uploads = AsyncMock(return_value=_saved() * 2)
        await upload_media(
            _staff_request(),
            files=[_upload("a.png", PNG_BYTES), _upload("b.pdf", PDF_BYTES)],
            alt_text="Alt", caption="Cap", db=mock_db,
        )
        assert len(mock_media.save_uploads.call_args[0][0]) == 2
        kwargs = mock_media.save_uploads.call_args[1]
        assert kwargs.get("alt_text") == "Alt"
        assert kwargs.get("caption") == "Cap"


async def test_upload_media_rejects_non_staff(mock_db):
    from fastapi import HTTPException
    from src.modules.media.router import upload_media

    with patch("src.modules.media.router.media_service") as mock_media:
        mock_media.save_uploads = AsyncMock(return_value=_saved())
        with pytest.raises(HTTPException) as exc:
            await upload_media(
                _golfer_request(), files=[_upload("a.jpg", JPEG_BYTES)],
                alt_text=None, caption=None, db=mock_db,
            )
        assert exc.value.status_code == 403
        mock_media.save_uploads.assert_not_called()


@pytest.mark.parametrize(
    "name,data",
    [
        ("evil.svg", b"<svg onload=alert(1)>"),
        ("page.html", b"<html></html>"),
        ("fake.jpg", b"<html>not a jpeg</html>"),
        ("fake.pdf", JPEG_BYTES),
        ("empty.png", b""),
        ("noext", JPEG_BYTES),
    ],
)
async def test_upload_media_rejects_bad_type_or_content(mock_db, name, data):
    from fastapi import HTTPException
    from src.modules.media.router import upload_media

    with patch("src.modules.media.router.media_service") as mock_media:
        mock_media.save_uploads = AsyncMock(return_value=_saved())
        with pytest.raises(HTTPException) as exc:
            await upload_media(
                _staff_request(), files=[_upload(name, data)],
                alt_text=None, caption=None, db=mock_db,
            )
        assert exc.value.status_code == 400
        mock_media.save_uploads.assert_not_called()


async def test_upload_media_rejects_oversized_file(mock_db):
    from fastapi import HTTPException
    from src.modules.media import router as media_router

    big = JPEG_BYTES + b"\x00" * (media_router.MEDIA_UPLOAD_MAX_BYTES)
    with patch("src.modules.media.router.media_service") as mock_media:
        mock_media.save_uploads = AsyncMock(return_value=_saved())
        with pytest.raises(HTTPException) as exc:
            await media_router.upload_media(
                _staff_request(), files=[_upload("big.jpg", big)],
                alt_text=None, caption=None, db=mock_db,
            )
        assert exc.value.status_code == 400
        mock_media.save_uploads.assert_not_called()


async def test_upload_media_empty_files_list_rejected(mock_db):
    from fastapi import HTTPException
    from src.modules.media.router import upload_media

    with patch("src.modules.media.router.media_service") as mock_media:
        mock_media.save_uploads = AsyncMock(return_value=[])
        with pytest.raises(HTTPException) as exc:
            await upload_media(
                _staff_request(), files=[], alt_text=None, caption=None, db=mock_db
            )
        assert exc.value.status_code == 400


async def test_media_object_names_are_random():
    service: MediaService = MediaService.__new__(MediaService)
    a = service._generate_object_name("logo.png")
    b = service._generate_object_name("logo.png")
    assert a != b
    assert a.endswith(".png") and "logo" not in a


async def test_media_service_rejects_non_pdf_document():
    # Build a MediaService instance without running __init__
    service: MediaService = MediaService.__new__(MediaService)
    # Minimal attributes needed for save_upload
    service.manager = None
    service.client = Mock()
    service.bucket = "public"
    service.secure = False
    service.endpoint = "minio"
    service.public_base_url = ""
    service.scheme = "http"
    service.host = ""
    service.port = ""
    service.ensure_bucket_exists = Mock()

    class DummyUpload:
        def __init__(self, data: bytes):
            self.file = io.BytesIO(data)

    dummy = DummyUpload(b"hello world")

    from fastapi import HTTPException
    # A .txt file will be treated as a 'document' but not PDF -> should raise
    with pytest.raises(HTTPException) as exc_info:
        await service.save_upload(
            dummy,
            original_name="notes.txt",
            save_to_db=False,
        )
    # Status code should be 400
    assert exc_info.value.status_code == 400
