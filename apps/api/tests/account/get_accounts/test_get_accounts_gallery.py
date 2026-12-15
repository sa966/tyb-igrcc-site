"""
Integration tests for /accounts/gallery endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_accounts_gallery_success(client: AsyncClient, admin_headers: dict):
    """Test get accounts gallery (admin)."""
    # First get an account id
    response = await client.get("/accounts/", headers=admin_headers)
    assert response.status_code == 200
    accounts = response.json()["data"]
    if not accounts:
        pytest.skip("No accounts found to test gallery")
    
    account_id = accounts[0]["id"]
    
    # Test gallery for this account
    gallery_response = await client.get(f"/accounts/gallery/?account_id={account_id}", headers=admin_headers)
    assert gallery_response.status_code == 200
    data = gallery_response.json()
    
    # In this system, empty data lists might be filtered out by Ok response
    items = data.get("data", [])
    
    # If there are items, verify the fields
    if items:
        item = items[0]
        assert "file_size_bytes" in item
        assert "file_format" in item
