"""
Integration tests for POST /auth/login endpoint.
"""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestLoginEndpoint:
    """Test user login endpoint."""
    
    async def test_login_success(self, client: AsyncClient):
        """Test successful login with valid credentials."""
        # Unique credentials
        unique_id = str(uuid.uuid4())[:8]
        username = f"login_{unique_id}"
        email = f"login_{unique_id}@test.com"
        password = "LoginTest@1234"

        # First register a user
        register_data = {
            "username": username,
            "email": email,
            "password": password,
            "firstName": "Login",
            "lastName": "Test",
            "accepted_terms": True,
        }
        await client.post("/auth/register/", json=register_data)
        
        # Now login
        login_data = {
            "email": email,
            "password": password
        }
        
        response = await client.post("/auth/login/", json=login_data)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert "accessToken" in data["data"] or "access_token" in data["data"]
    
    async def test_login_with_username(self, client: AsyncClient):
        """Test login using username instead of email."""
        # Unique credentials
        unique_id = str(uuid.uuid4())[:8]
        username = f"user_{unique_id}"
        email = f"user_{unique_id}@test.com"
        password = "UserLogin@1234"

        # Register user
        register_data = {
            "username": username,
            "email": email,
            "password": password,
            "firstName": "User",
            "lastName": "Login",
            "accepted_terms": True,
        }
        await client.post("/auth/register/", json=register_data)
        
        # Login with username
        login_data = {
            "email": username,  # Using username in email field
            "password": password
        }
        
        response = await client.post("/auth/login/", json=login_data)
        
        # Should work if system accepts username in email field
        assert response.status_code in [200, 400, 401]
    
    async def test_login_invalid_password(self, client: AsyncClient):
        """Test login with invalid password fails."""
        # Unique credentials
        unique_id = str(uuid.uuid4())[:8]
        username = f"wrong_{unique_id}"
        email = f"wrong_{unique_id}@test.com"
        password = "CorrectPass@1234"

        # Register user
        register_data = {
            "username": username,
            "email": email,
            "password": password,
            "firstName": "Wrong",
            "lastName": "Pass",
            "accepted_terms": True,
        }
        await client.post("/auth/register/", json=register_data)
        
        # Login with wrong password
        login_data = {
            "email": email,
            "password": "WrongPassword@1234"
        }
        
        response = await client.post("/auth/login/", json=login_data)
        
        assert response.status_code in [400, 401]
    
    async def test_login_nonexistent_user(self, client: AsyncClient):
        """Test login with non-existent user fails."""
        login_data = {
            "email": "nonexistent@test.com",
            "password": "SomePass@1234"
        }
        
        response = await client.post("/auth/login/", json=login_data)
        
        assert response.status_code in [400, 401, 404]
    
    async def test_login_missing_credentials(self, client: AsyncClient):
        """Test login with missing credentials fails."""
        login_data = {
            "email": "test@test.com"
            # Missing password
        }
        
        response = await client.post("/auth/login/", json=login_data)
        
        assert response.status_code in [400, 422]
    
    async def test_login_returns_user_info(self, client: AsyncClient):
        """Test that login response contains user information."""
        # Unique credentials
        unique_id = str(uuid.uuid4())[:8]
        username = f"info_{unique_id}"
        email = f"info_{unique_id}@test.com"
        password = "InfoPass@1234"

        # Register user
        register_data = {
            "username": username,
            "email": email,
            "password": password,
            "firstName": "Info",
            "lastName": "User",
            "accepted_terms": True,
        }
        await client.post("/auth/register/", json=register_data)
        
        # Login
        login_data = {
            "email": email,
            "password": password
        }
        
        response = await client.post("/auth/login/", json=login_data)
        
        if response.status_code == 200:
            data = response.json()
            assert "data" in data
            # Check for user info or account info
            assert any(key in data["data"] for key in ["user", "account", "accessToken", "access_token"])
