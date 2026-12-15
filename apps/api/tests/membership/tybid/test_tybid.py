"""
Integration tests for TYBID Lookup (GET /memberships/tybid/).

TYBIDs are login identifiers and no longer public: the lookup is staff-only.
Public member cards use the opaque public id (/memberships/public/{public_id}/).
"""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestTybidLookup:

    async def test_get_member_by_tybid_success(self, client: AsyncClient, admin_headers: dict, make_member):
        member = await make_member(first_name="Tybid", last_name="Lookup")
        assert member["tybid"], "membership insert should assign a TYBID"

        response = await client.get(f"/memberships/tybid/?tybid={member['tybid']}", headers=admin_headers)
        assert response.status_code == 200
        assert "data" in response.json()

    async def test_get_member_by_tybid_requires_auth(self, client: AsyncClient):
        response = await client.get("/memberships/tybid/?tybid=JO/001")
        assert response.status_code == 401

    async def test_get_member_by_tybid_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        response = await client.get("/memberships/tybid/?tybid=JO/001", headers=golfer_headers)
        assert response.status_code == 403

    async def test_get_member_by_tybid_missing_param(self, client: AsyncClient, admin_headers: dict):
        """Missing tybid param."""
        response = await client.get("/memberships/tybid/", headers=admin_headers)
        assert response.status_code == 422
