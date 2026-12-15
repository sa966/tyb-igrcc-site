"""Integration tests for Account Profile endpoint (GET /accounts/profile/)."""

import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestAccountProfile:

    async def test_get_profile_success(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Test getting account profile with new fields."""
        response = await client.get("/accounts/profile/", headers=admin_headers)
        assert response.status_code == 200
        
        data = response.json()
        assert "data" in data
        profile = data["data"]
        
        # Verify requested fields (mandatory or non-null defaults)
        assert "totalRounds" in profile
        assert "totalConnections" in profile
        assert "playingHcp" in profile
        assert "membershipStatus" in profile
        
        # Verify types
        assert isinstance(profile["membershipStatus"], dict)
        assert isinstance(profile["totalRounds"], int)
        assert isinstance(profile["totalConnections"], int)
        assert isinstance(profile["playingHcp"], float)

        # Optional fields might be missing if null (filtered out)
        # But we want to ensure they are at least in our mapping
        # membership might be None for admin, so it gets filtered
