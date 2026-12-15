"""Legal pages content API and the URLs the public config hands the app."""

import sys
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

sys.modules.setdefault("src.services.sso", Mock())

from src.modules.legal import service as legal_module  # noqa: E402
from src.modules.legal.service import DEFAULT_BODIES, LegalService, normalize_slug  # noqa: E402

pytestmark = pytest.mark.asyncio

_REAL_BASE_URL = legal_module.public_web_base_url


class FakeRepo:
    def __init__(self):
        self.rows = {}

    async def list_documents(self):
        return list(self.rows.values())

    async def get_document(self, slug):
        return self.rows.get(slug)

    async def upsert_document(self, slug, title, body, updated_by):
        row = {"slug": slug, "title": title, "body": body, "updated_by": updated_by,
               "updated_at": datetime(2026, 10, 10, tzinfo=timezone.utc)}
        self.rows[slug] = row
        return row


@pytest.fixture(autouse=True)
def web_base():
    with patch.object(legal_module, "public_web_base_url", AsyncMock(return_value="https://club.example")):
        yield


@pytest.fixture
def repo():
    return FakeRepo()


@pytest.fixture
def service(repo):
    return LegalService(Mock(), repository=repo)


async def test_slug_normalisation():
    assert normalize_slug("club-rules") == "club_rules"
    assert normalize_slug("Privacy") == "privacy"
    assert normalize_slug("terms-and-conditions") == "terms"
    assert normalize_slug("manage") is None


async def test_defaults_served_until_staff_save(service):
    doc = await service.get_document("privacy")
    assert doc["is_default"] is True
    assert doc["body"] == DEFAULT_BODIES["privacy"]
    assert doc["url"] == "https://club.example/privacy"
    listed = await service.list_documents()
    assert [d["slug"] for d in listed] == ["privacy", "terms", "club_rules"]
    assert "body" not in listed[0]
    assert listed[2]["url"] == "https://club.example/club-rules"


async def test_staff_update_then_public_read(service):
    saved = await service.update_document(
        "club-rules", {"title": "  Club Rules 2026 ", "body": "# Dress\r\nCollared shirts.\r\n"}, "staff-1"
    )
    assert saved["slug"] == "club_rules" and saved["title"] == "Club Rules 2026"
    assert saved["body"] == "# Dress\nCollared shirts."
    doc = await service.get_document("club_rules")
    assert doc["is_default"] is False and doc["body"] == "# Dress\nCollared shirts."


async def test_update_validation(service):
    with pytest.raises(HTTPException) as exc:
        await service.update_document("terms", {"body": "   "}, "s")
    assert exc.value.detail["code"] == "BODY_REQUIRED"
    with pytest.raises(HTTPException) as exc:
        await service.update_document("terms", {"body": "x" * 100_001}, "s")
    assert exc.value.detail["code"] == "BODY_TOO_LONG"
    with pytest.raises(HTTPException) as exc:
        await service.update_document("cookies", {"body": "x"}, "s")
    assert exc.value.status_code == 404


async def test_unknown_page_404(service):
    with pytest.raises(HTTPException) as exc:
        await service.get_document("nope")
    assert exc.value.status_code == 404


async def test_db_failure_falls_back_to_defaults():
    class Broken:
        async def get_document(self, slug):
            raise RuntimeError("relation does not exist")

        async def list_documents(self):
            raise RuntimeError("relation does not exist")

    service = LegalService(Mock(), repository=Broken())
    assert (await service.get_document("terms"))["is_default"] is True
    assert len(await service.list_documents()) == 3


async def test_router_requires_staff_for_manage():
    from fastapi import Request

    from src.modules.legal.router import manage_update

    request = Mock(spec=Request)
    request.state = Mock(current_user={"sub": "g1", "account_type": "golfer"})
    with pytest.raises(Exception) as exc:
        await manage_update("terms", request, db=Mock())
    assert exc.value.status_code == 403


# ------------------------------------------------------------- public config


async def test_public_config_returns_legal_urls():
    from src.modules.config import router as config_router

    with patch.object(config_router.settings_service, "get_app_update_settings", AsyncMock(return_value=None)), \
            patch.object(legal_module, "public_web_base_url", _REAL_BASE_URL), \
            patch("src.modules.legal.service.config", lambda key, default="": "https://tyb.example/" if key == "APP_BASE_URL" else default):
        response = await config_router.get_public_config()
    body = response.body if hasattr(response, "body") else None
    import json

    data = json.loads(body)["data"] if body else response["data"]
    assert data["privacy_url"] == "https://tyb.example/privacy"
    assert data["terms_url"] == "https://tyb.example/terms"
    assert data["club_rules_url"] == "https://tyb.example/club-rules"
    assert data["delete_account_url"] == "https://tyb.example/delete-account"
