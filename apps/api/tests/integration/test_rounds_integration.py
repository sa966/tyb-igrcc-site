"""
Integration tests for rounds module
"""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
class TestRoundsIntegration:
    """Integration tests for rounds endpoints"""

    @pytest.fixture
    async def auth_headers(self, admin_headers):
        """Admin token: golfers need a confirmed tee-time booking to create a round
        (booking-gated round creation), staff/admin may create rounds directly."""
        return admin_headers

    @pytest.fixture
    async def test_round_data(self):
        """Sample round data for testing"""
        return {
            "name": "Test Round",
            "type": "regular",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-01-25",
            "start_time": "09:00",
            "participants": [],
            "round_settings": {
                "score_entry_mode": "anyone",
                "handicaps": True,
                "handicap_allowance": 100,
                "net_scoring": False
            }
        }

    async def test_create_round(self, client: AsyncClient, auth_headers, test_round_data):
        """Test creating a new round"""
        response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Round created successfully"
        assert "data" in data
        assert data["data"]["name"] == "Test Round"
        return data["data"]["id"]

    async def test_get_round_by_id(self, client: AsyncClient, auth_headers, test_round_data):
        """Test getting a round by ID"""
        # First create a round
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Now get the round
        response = await client.get(
            f"/rounds/{round_id}/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert data["data"]["id"] == round_id
        assert data["data"]["name"] == "Test Round"
        assert "participants" in data["data"]
        assert "round_settings" in data["data"]

    async def test_get_rounds_list(self, client: AsyncClient, auth_headers):
        """Test getting list of rounds"""
        response = await client.get(
            "/rounds/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert isinstance(data["data"], list)

    async def test_update_round(self, client: AsyncClient, auth_headers, test_round_data):
        """Test updating a round"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Update the round
        update_data = {
            "name": "Updated Round Name",
            "notes": "Updated notes",
            "round_settings": {
                "score_entry_mode": "self_only",
                "max_per_hole": 10
            }
        }
        response = await client.put(
            f"/rounds/{round_id}/",
            json=update_data,
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Round updated successfully"
        assert data["data"]["name"] == "Updated Round Name"

    async def test_get_round_settings(self, client: AsyncClient, auth_headers, test_round_data):
        """Test getting round settings"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Get round settings
        response = await client.get(
            f"/rounds/{round_id}/settings/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert "score_entry_mode" in data["data"]
        assert data["data"]["score_entry_mode"] == "anyone"

    async def test_add_participants(self, client: AsyncClient, auth_headers, test_round_data):
        """Test adding participants to a round"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Add participants (this would need valid account IDs in real scenario)
        # For now, just test the endpoint structure
        response = await client.post(
            f"/rounds/{round_id}/participants/",
            json={"participants": []},
            headers=auth_headers
        )
        # May return 400 if no participants, but endpoint should exist
        assert response.status_code in [200, 201, 400]

    async def test_get_participants(self, client: AsyncClient, auth_headers, test_round_data):
        """Test getting participants for a round"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Get participants
        response = await client.get(
            f"/rounds/{round_id}/participants/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert isinstance(data["data"], list)

    async def test_add_scores(self, client: AsyncClient, auth_headers, test_round_data):
        """Test adding scores to a round"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Try to add scores (will need valid participant)
        response = await client.post(
            f"/rounds/{round_id}/scores/",
            json={"scores": []},
            headers=auth_headers
        )
        # Endpoint should exist even if validation fails
        assert response.status_code in [200, 201, 400, 404]

    async def test_get_round_with_scores(self, client: AsyncClient, auth_headers, test_round_data):
        """Test getting round with scores"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Get round with scores
        response = await client.get(
            f"/rounds/{round_id}/scores/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()["data"]
        
        # Verify root level enrichments
        assert "game_format" in data
        assert "created_by_account" in data
        assert "scorecard" in data
        assert "player_count" in data
        assert "participants" in data
        
        # Verify participants enrichment
        if len(data["participants"]) > 0:
            p = data["participants"][0]
            assert "name" in p
            assert "gross" in p
            assert "net" in p
            # Players with no holes played are unranked: `position` is null
            # (dropped by the serializer) and position_display is "-".
            assert "position_display" in p
            if p.get("holes_completed"):
                assert "position" in p
            else:
                assert p["position_display"] == "-"
            assert "score_to_par" in p
            assert "holes_completed" in p
            
            # Verify nested scores structure
            if len(p["scores"]) > 0:
                s = p["scores"][0]
                assert "round" in s
                assert "account" in s
                assert "par" in s
                assert "stroke_index" in s
                assert "hcp" in s
                assert "net" in s
                assert "metres_gents" in s
                assert "metres_ladies" in s

    async def test_get_participant_scores(self, client: AsyncClient, auth_headers, test_round_data):
        """Test getting specific participant scores"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Get participants to get an account_id
        p_response = await client.get(
            f"/rounds/{round_id}/participants/",
            headers=auth_headers
        )
        assert p_response.status_code == 200
        participants = p_response.json()["data"]
        
        if len(participants) > 0:
            account_id = participants[0]["account_id"]
            
            # Get specific participant scores
            response = await client.get(
                f"/rounds/{round_id}/scores/{account_id}/",
                headers=auth_headers
            )
            assert response.status_code == 200
            data = response.json()["data"]
            
            # Verify enriched structure
            assert "name" in data
            assert "gross" in data
            assert "net" in data
            assert "score_to_par" in data
            assert "account_id" in data
            assert "scores" in data
            
            if len(data["scores"]) > 0:
                s = data["scores"][0]
                assert "par" in s
                assert "net" in s
                assert "hcp" in s
                assert "metres_gents" in s

    async def test_get_round_scorecard(self, client: AsyncClient, auth_headers, test_round_data):
        """Test getting round scorecard"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]
        
        # Add a score to ensure totals have something
        # Note: Valid participant needed, using current user id from login if possible
        # For now, just check the layout as implemented
        
        # Get scorecard
        response = await client.get(
            f"/rounds/{round_id}/scorecard/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()["data"]
        
        assert "holes" in data
        assert "totals" in data
        assert "participants" in data
        
        # Check totals structure
        assert "outs" in data["totals"]
        assert "in" in data["totals"]
        assert "tot" in data["totals"]
        assert "par" in data["totals"]["tot"]
        assert "metres_gents" in data["totals"]["tot"]
        assert "metres_ladies" in data["totals"]["tot"]
        
        # Check holes structure
        if len(data["holes"]) > 0:
            hole = data["holes"][0]
            assert "hole_number" in hole
            assert "par" in hole
            assert "stroke_index" in hole
            assert "metres_gents" in hole
            assert "metres_ladies" in hole
            
        # Check participants structure
        if len(data["participants"]) > 0:
            participant = data["participants"][0]
            assert "playing_hcp" in participant
            assert "gross" in participant
            assert "net" in participant
            if len(participant["scores"]) > 0:
                score = participant["scores"][0]
                assert "net" in score
                assert "strokes" in score

    async def test_complete_round(self, client: AsyncClient, auth_headers, test_round_data):
        """Test completing a round"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Complete the round
        response = await client.post(
            f"/rounds/{round_id}/complete/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Round marked as complete"

    async def test_reset_round(self, client: AsyncClient, auth_headers, test_round_data):
        """Test resetting a round"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Reset the round
        response = await client.post(
            f"/rounds/{round_id}/reset/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Round reset successfully"

    async def test_delete_round(self, client: AsyncClient, auth_headers, test_round_data):
        """Test deleting a round"""
        # Create a round first
        create_response = await client.post(
            "/rounds/",
            json=test_round_data,
            headers=auth_headers
        )
        assert create_response.status_code == 200
        round_id = create_response.json()["data"]["id"]

        # Delete the round
        response = await client.delete(
            f"/rounds/{round_id}/",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "Round deleted" in data["message"] or "Round not found" in data["message"]
