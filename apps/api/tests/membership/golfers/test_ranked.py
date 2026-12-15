"""
Integration tests for Golfer Rankings (GET /memberships/golfers/ranked/).
"""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestGolferRankings:
    
    async def test_get_ranked_golfers_success(self, client: AsyncClient):
        """Test getting ranked golfers."""
        response = await client.get("/memberships/golfers/ranked/")
        
        # Public endpoint
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        # Contains 'golfers' list
        assert "golfers" in data["data"]

    async def test_compare_golfers(self, client: AsyncClient):
        """Comparison is keyed by opaque public ids; TYBIDs are no longer public."""
        response = await client.get("/memberships/golfers/compare/?tybid_a=A&tybid_b=B")
        assert response.status_code == 422  # public_id_a/public_id_b required

    async def test_compare_golfers_by_public_id(self, client: AsyncClient, make_member):
        a = await make_member(first_name="Compare", last_name="Alpha")
        b = await make_member(first_name="Compare", last_name="Beta")
        response = await client.get(
            f"/memberships/golfers/compare/?public_id_a={a['public_id']}&public_id_b={b['public_id']}"
        )
        assert response.status_code == 200
        body = response.text
        # Public payload: no TYBID or contact details.
        for secret in (a["tybid"], b["tybid"], a["email"], b["email"]):
            assert secret not in body
