"""Integration tests for getting rounds."""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestGetRounds:
    
    async def test_get_rounds_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting rounds (Admin)."""
        response = await client.get("/rounds/", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_get_rounds_with_pagination(self, client: AsyncClient, admin_headers: dict):
        """Test getting rounds with pagination."""
        response = await client.get("/rounds/?page=1&page_size=10", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_get_rounds_golfer(self, client: AsyncClient, golfer_headers: dict):
        """Test getting rounds as a golfer."""
        response = await client.get("/rounds/", headers=golfer_headers)
        
        assert response.status_code == 200

    async def test_get_round_invitations_success(self, client: AsyncClient, golfer_headers: dict):
        """Test getting round invitations for authenticated user."""
        response = await client.get("/rounds/invitations/", headers=golfer_headers)
        
        assert response.status_code == 200

    async def test_get_rounds_unauthorized(self, client: AsyncClient):
        """Test getting rounds without authentication fails."""
        response = await client.get("/rounds/")
        
        assert response.status_code == 401
