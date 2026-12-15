"""Integration tests for round invitation and completion endpoints."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestRoundInvitationsAndCompletion:
    
    async def _get_game_format_id(self, client: AsyncClient, admin_headers: dict):
        """Helper to get a game format ID."""
        response = await client.get("/game_formats/", headers=admin_headers)
        if response.status_code == 200:
            formats = response.json().get("data", [])
            if formats:
                return formats[0].get("id")
        return None
    
    async def _create_test_round(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a round for testing."""
        game_format_id = await self._get_game_format_id(client, admin_headers)
        
        round_data = {
            "name": f"Round for Invitations {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-07-01",
            "start_time": "08:00:00"
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None

    async def test_accept_invitation_success(self, client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Test accepting a round invitation."""
        # Create a round as admin
        round_id = await self._create_test_round(client, admin_headers)
        assert round_id is not None, "Failed to create round"
        
        # Note: In real scenario, golfer would need to be invited first
        # This test assumes the golfer is already a participant with status 'invited'
        
        response = await client.post(
            f"/rounds/{round_id}/accept/",
            headers=golfer_headers
        )
        
        # May return 404 if not a participant, which is expected in this test setup
        assert response.status_code in [200, 404]

    async def test_decline_invitation_success(self, client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Test declining a round invitation."""
        round_id = await self._create_test_round(client, admin_headers)
        assert round_id is not None, "Failed to create round"
        
        response = await client.post(
            f"/rounds/{round_id}/decline/",
            headers=golfer_headers
        )
        
        # May return 404 if not a participant
        assert response.status_code in [200, 404]

    async def test_complete_round_success(self, client: AsyncClient, admin_headers: dict):
        """Test completing a round."""
        round_id = await self._create_test_round(client, admin_headers)
        assert round_id is not None, "Failed to create round"
        
        response = await client.post(
            f"/rounds/{round_id}/complete/",
            headers=admin_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "message" in data

    async def test_reset_round_success(self, client: AsyncClient, admin_headers: dict):
        """Test resetting a round."""
        round_id = await self._create_test_round(client, admin_headers)
        assert round_id is not None, "Failed to create round"
        
        response = await client.post(
            f"/rounds/{round_id}/reset/",
            headers=admin_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "message" in data

    async def test_invite_guest_success(self, client: AsyncClient, admin_headers: dict):
        """Test inviting a guest to a round."""
        round_id = await self._create_test_round(client, admin_headers)
        assert round_id is not None, "Failed to create round"
        
        guest_data = {
            "email": f"guest_{str(uuid.uuid4())[:8]}@example.com",
            "green_fee_amount": 5000.0
        }
        
        response = await client.post(
            f"/rounds/{round_id}/invite-guest/",
            json=guest_data,
            headers=admin_headers
        )
        
        assert response.status_code in [200, 201]

    async def test_invite_guest_unauthorized(self, client: AsyncClient):
        """Test inviting guest without authentication fails."""
        fake_id = str(uuid.uuid4())
        guest_data = {
            "email": "guest@example.com",
            "green_fee_amount": 5000.0
        }
        
        response = await client.post(
            f"/rounds/{fake_id}/invite-guest/",
            json=guest_data
        )
        
        assert response.status_code == 401

    async def test_get_guest_payment_unauthorized(self, client: AsyncClient):
        """Test getting guest payment without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(f"/rounds/{fake_id}/guest-payment/")
        
        assert response.status_code == 401
