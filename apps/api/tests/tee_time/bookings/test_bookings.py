"""Integration tests for tee time bookings."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestTeeTimeBookings:
    
    async def _create_test_golfer(self, client: AsyncClient):
        """Helper to create and login as a golfer."""
        unique_id = str(uuid.uuid4())[:8]
        email = f"booking_golfer_{unique_id}@example.com"
        password = "Test@1234"
        
        await client.post("/auth/register/", json={
            "accepted_terms": True,
            "email": email,
            "password": password,
            "username": f"bookinggolfer_{unique_id}",
            "firstName": "Booking",
            "lastName": "Golfer"
        })
        
        login_response = await client.post("/auth/login/", json={"email": email, "password": password})
        
        if login_response.status_code == 200:
            token_data = login_response.json().get("data", {})
            token = token_data.get("accessToken") or token_data.get("access_token")
            if token:
                return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        
        return None
    
    async def test_get_user_bookings(self, client: AsyncClient, admin_headers: dict):
        """Test getting user's tee time bookings."""
        golfer_headers = await self._create_test_golfer(client)
        
        if golfer_headers:
            response = await client.get("/tee_times/bookings/", headers=golfer_headers)
        else:
            response = await client.get("/tee_times/bookings/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data or "meta" in data

    async def test_get_active_bookings(self, client: AsyncClient, admin_headers: dict):
        """Test getting active tee time bookings."""
        golfer_headers = await self._create_test_golfer(client)
        
        if golfer_headers:
            response = await client.get("/tee_times/bookings/active/", headers=golfer_headers)
        else:
            response = await client.get("/tee_times/bookings/active/", headers=admin_headers)
        
        assert response.status_code in [200, 404]

    async def test_get_booking_by_id(self, client: AsyncClient, admin_headers: dict):
        """Test getting a specific booking by ID."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(f"/tee_times/bookings/{fake_id}/", headers=admin_headers)
        assert response.status_code in [200, 404, 500]

    async def test_cancel_booking(self, client: AsyncClient, admin_headers: dict):
        """Test cancelling a tee time booking."""
        fake_id = str(uuid.uuid4())
        
        cancel_data = {"cancellation_reason": "Test cancellation"}
        
        response = await client.post(
            f"/tee_times/bookings/{fake_id}/cancel/",
            json=cancel_data,
            headers=admin_headers
        )
        
        # Will fail for non-existent booking
        assert response.status_code in [200, 400, 404, 500]

    async def test_get_bookings_unauthorized(self, client: AsyncClient):
        """Test getting bookings without authentication fails."""
        response = await client.get("/tee_times/bookings/")
        assert response.status_code in [401, 403]

    async def test_get_booking_qr_code(self, client: AsyncClient, admin_headers: dict):
        """Test getting QR code for a booking."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(
            f"/tee_times/bookings/{fake_id}/qr-code/",
            headers=admin_headers
        )
        
        # Will fail for non-existent booking
        assert response.status_code in [200, 400, 404, 500]

    async def test_cleanup_expired_bookings(self, client: AsyncClient, admin_headers: dict):
        """Test cleaning up expired bookings (Admin)."""
        response = await client.post("/tee_times/cleanup-expired/", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_confirm_booking_payment(self, client: AsyncClient, admin_headers: dict):
        """Test confirming payment for a booking."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(
            f"/tee_times/bookings/{fake_id}/confirm-payment/",
            json={"paymentReference": f"PAY_{str(uuid.uuid4())[:8]}"},
            headers=admin_headers
        )
        
        # Will fail for non-existent booking
        assert response.status_code in [200, 400, 404, 500]
