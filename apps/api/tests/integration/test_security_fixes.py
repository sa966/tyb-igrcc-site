"""
Regression tests for earlier security fixes.

All /api/v1 routes except an explicit public allowlist sit behind
AuthMiddleware, so each request here carries a real token from the shared
``golfer_headers`` / ``admin_headers`` fixtures (an unauthenticated request
is rejected with 401 before it ever reaches the router under test).
"""
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture(autouse=True)
def mock_external_deps():
    with patch("src.services.media.Minio"):
        yield


async def test_tee_times_filter_boolean_parsing(client: AsyncClient, golfer_headers: dict):
    """Boolean query parameters (e.g. isAvailable=true) are parsed to real booleans."""
    with patch("src.modules.tee_time.router.TeeTimeManager") as MockManager:
        mock_instance = MockManager.return_value
        mock_instance.get_data = AsyncMock(return_value={"data": [], "meta": {}})
        mock_instance.is_member = AsyncMock(return_value=False)

        response = await client.get("/tee_times/?isAvailable=true", headers=golfer_headers)
        assert response.status_code == 200

        call_args = mock_instance.get_data.call_args
        assert call_args is not None
        filters = call_args[1].get("filters", {})
        assert filters.get("is_available") is True


async def test_tee_time_generation_requires_auth(client: AsyncClient):
    response = await client.post("/tee_times/generate/", json={"start_date": "2026-01-01"})
    assert response.status_code == 401


async def test_tee_time_generation_access_control(client: AsyncClient, golfer_headers: dict):
    """Tee time generation is admin/staff only: a golfer gets 403."""
    with patch("src.modules.tee_time.router.TeeTimeManager") as MockManager:
        MockManager.return_value.generate_tee_times = AsyncMock(return_value=[])
        response = await client.post(
            "/tee_times/generate/", json={"start_date": "2026-01-01"}, headers=golfer_headers
        )
        assert response.status_code == 403
        MockManager.return_value.generate_tee_times.assert_not_called()

        with patch("src.modules.tee_time.router.auth.require_permission") as mock_auth:
            await client.post(
                "/tee_times/generate/", json={"start_date": "2026-01-01"}, headers=golfer_headers
            )
            mock_auth.assert_called_once()
            args, kwargs = mock_auth.call_args
            roles = kwargs.get("roles", args[1] if len(args) > 1 else [])
            assert set(roles) <= {"admin", "staff"}
            assert "admin" in roles


async def test_collection_access_control(client: AsyncClient, golfer_headers: dict):
    """Generic collection CRUD endpoints are admin-only: a golfer gets 403."""
    with patch("src.modules.collection.router.CollectionManager") as MockManager:
        MockManager.return_value.get_data = AsyncMock(return_value={"data": [], "meta": {}})
        response = await client.get("/some_table/", headers=golfer_headers)
        assert response.status_code == 403
        MockManager.return_value.get_data.assert_not_called()

        with patch("src.modules.collection.router.auth.require_permission") as mock_auth:
            await client.get("/some_table/", headers=golfer_headers)
            mock_auth.assert_called()
            args, kwargs = mock_auth.call_args
            roles = kwargs.get("roles", args[1] if len(args) > 1 else [])
            assert list(roles) == ["admin"]


async def test_collection_requires_auth(client: AsyncClient):
    response = await client.get("/some_table/")
    assert response.status_code == 401
