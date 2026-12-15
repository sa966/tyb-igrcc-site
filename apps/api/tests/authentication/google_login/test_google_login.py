"""
Integration tests for POST /auth/google/login endpoint.
"""
import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestGoogleLoginEndpoint:
    """Test Google OAuth login endpoint."""
    
    async def test_google_login_invalid_token(self, client: AsyncClient):
        """Test Google login with invalid ID token fails."""
        login_data = {
            "idToken": "invalid_token_string"
        }
        
        response = await client.post("/auth/google/login", json=login_data)
        
        # Should fail with invalid token
        assert response.status_code in [400, 401]
    
    async def test_google_login_missing_token(self, client: AsyncClient):
        """Test Google login with missing ID token fails."""
        login_data = {}
        
        response = await client.post("/auth/google/login", json=login_data)
        
        assert response.status_code in [400, 422]
    
    async def test_google_login_endpoint_exists(self, client: AsyncClient):
        """Test that Google login endpoint exists."""
        response = await client.post("/auth/google/login", json={"idToken": "test"})
        
        # Should not return 404
        assert response.status_code != 404
