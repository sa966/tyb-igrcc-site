"""
Integration tests for POST /auth/refresh endpoint.
"""
import pytest
import uuid
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestRefreshToken:
    """Test refresh token endpoint."""

    async def test_refresh_token_success(self, client: AsyncClient):
        """Test token refresh with valid refresh token."""
        # 1. Register a new user
        uid = str(uuid.uuid4())[:8]
        email = f"refresh_{uid}@example.com"
        password = "Password123!"
        username = f"ref_{uid}"
        
        reg_resp = await client.post("/auth/register/", json={
            "email": email,
            "password": password,
            "username": username,
            "firstName": "Refresh",
            "lastName": "User",
            "isVerified": True,
            "isActive": True,
            "accepted_terms": True,
        })
        assert reg_resp.status_code in [200, 201]

        # 2. Login to get refresh token
        login_resp = await client.post("/auth/login/", json={
            "email": email,
            "password": password
        })
        assert login_resp.status_code == 200
        
        data = login_resp.json()["data"]
        # Try both keys as per convention
        refresh_token = data.get("refreshToken") or data.get("refresh_token")
        assert refresh_token, "Refresh token not found in login response"

        # 3. Call Refresh Endpoint
        # Endpoint expects "refresh_token" in payload
        response = await client.post(
            "/auth/refresh/", 
            json={"refresh_token": refresh_token}
        )
        assert response.status_code == 200
        
        refreshed_data = response.json()["data"]
        assert "accessToken" in refreshed_data or "access_token" in refreshed_data

    async def test_refresh_token_invalid(self, client: AsyncClient):
        """Test refresh with invalid token fails."""
        response = await client.post(
            "/auth/refresh/", json={"refresh_token": "invalid-token-123"}
        )
        assert response.status_code in [400, 401]
