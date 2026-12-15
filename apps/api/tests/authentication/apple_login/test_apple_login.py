"""
Integration tests for POST /auth/apple/login endpoint.
"""
import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestAppleLoginEndpoint:
    async def test_apple_login_invalid_token(self, client: AsyncClient):
        login_data = {"idToken": "invalid_token_string"}
        response = await client.post("/auth/apple/login", json=login_data)
        assert response.status_code in [400, 401]

    async def test_apple_login_missing_token(self, client: AsyncClient):
        response = await client.post("/auth/apple/login", json={})
        assert response.status_code in [400, 422]

    async def test_apple_login_endpoint_exists(self, client: AsyncClient):
        response = await client.post("/auth/apple/login", json={"idToken": "test"})
        assert response.status_code != 404
