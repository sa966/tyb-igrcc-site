"""
Integration tests for get_accounts endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_accounts_success(client: AsyncClient, admin_headers: dict):
        """Test get all accounts (admin)."""
        response = await client.get("/accounts/", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        if data["data"]:
            account = data["data"][0]
            # These fields should always be present (defaults or NOT NULL)
            assert "id" in account
            assert "firstName" in account
            assert "accountType" in account
            assert "isActive" in account
            assert "isVerified" in account
            assert "isGuest" in account
            assert "handicap" in account
            assert "playing_hcp" in account  # deliberately snake_case — matches @tyb/schema's Account.playing_hcp
            assert "status" in account
            assert "membershipStatus" in account
            assert "createdAt" in account
            assert "updatedAt" in account

async def test_get_accounts_with_pagination(client: AsyncClient, admin_headers: dict):
        """Test get accounts with pagination."""
        response = await client.get("/accounts/?page=1&page_size=10", headers=admin_headers)
        assert response.status_code == 200

async def test_get_accounts_with_search(client: AsyncClient, admin_headers: dict):
        """Test get accounts with search."""
        response = await client.get("/accounts/?query=test", headers=admin_headers)
        assert response.status_code == 200


async def test_get_accounts_unauthorized(client: AsyncClient):
        """Test get accounts without auth fails."""
        response = await client.get("/accounts/")
        assert response.status_code in [401, 403]

