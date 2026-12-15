"""
Integration tests for delete_account endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_delete_account_missing_id(client: AsyncClient, admin_headers: dict):
        """Test delete without account_id fails."""
        response = await client.delete("/accounts/", headers=admin_headers)
        assert response.status_code in [400, 422]


async def test_delete_account_success(client: AsyncClient, admin_headers: dict):
        """Test delete account (admin)."""
        response = await client.delete(
            "/accounts/?account_id=00000000-0000-0000-0000-000000000000", headers=admin_headers
        )
        assert response.status_code in [200, 404]


async def test_delete_account_unauthorized(client: AsyncClient):
        """Test delete without auth fails."""
        response = await client.delete("/accounts/?account_id=00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403]


