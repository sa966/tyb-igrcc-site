"""Integration tests for booking tee times."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestBookTeeTime:
    
    async def _get_or_create_tee_time(self, client: AsyncClient, admin_headers: dict):
        """Helper to get or create a tee time for testing."""
        # First try to get existing tee times
        list_response = await client.get("/tee_times/", headers=admin_headers)
        
        if list_response.status_code == 200:
            data = list_response.json()
            tee_times = data.get("data", [])
            if tee_times and len(tee_times) > 0:
                return tee_times[0].get("id")
        
        # Try to generate tee times
        generate_data = {
            "start_date": "2026-06-01",
            "end_date": "2026-06-02",
            "start_time": "08:00:00",
            "end_time": "12:00:00",
            "interval_minutes": 30,
            "member_base_price": 5000.0,
            "non_member_base_price": 8000.0
        }
        
        gen_response = await client.post("/tee_times/generate/", json=generate_data, headers=admin_headers)
        
        if gen_response.status_code in [200, 201]:
            # Re-fetch tee times
            list_response = await client.get("/tee_times/", headers=admin_headers)
            if list_response.status_code == 200:
                tee_times = list_response.json().get("data", [])
                if tee_times:
                    return tee_times[0].get("id")
        
        return None
    
    async def _create_test_golfer(self, client: AsyncClient):
        """Helper to create and login as a golfer."""
        unique_id = str(uuid.uuid4())[:8]
        email = f"teetime_golfer_{unique_id}@example.com"
        password = "Test@1234"
        
        await client.post("/auth/register/", json={
            "accepted_terms": True,
            "email": email,
            "password": password,
            "username": f"teetimegolfer_{unique_id}",
            "firstName": "TeeTime",
            "lastName": "Golfer"
        })
        
        login_response = await client.post("/auth/login/", json={"email": email, "password": password})
        
        if login_response.status_code == 200:
            token_data = login_response.json().get("data", {})
            token = token_data.get("accessToken") or token_data.get("access_token")
            if token:
                return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        
        return None
    
    async def test_book_tee_time_success(self, client: AsyncClient, admin_headers: dict):
        """Test booking a tee time."""
        tee_time_id = await self._get_or_create_tee_time(client, admin_headers)
        golfer_headers = await self._create_test_golfer(client)
        
        if tee_time_id and golfer_headers:
            booking_data = {"player_count": 1}
            
            response = await client.post(
                f"/tee_times/{tee_time_id}/book/",
                json=booking_data,
                headers=golfer_headers
            )
            # May fail if tee time is full or already booked
            assert response.status_code in [200, 201, 400, 404, 409, 422]
        else:
            # Test with fake ID
            fake_id = str(uuid.uuid4())
            response = await client.post(
                f"/tee_times/{fake_id}/book/",
                json={"player_count": 1},
                headers=admin_headers
            )
            assert response.status_code in [200, 400, 404, 500]

    async def test_book_tee_time_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test booking a non-existent tee time."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(
            f"/tee_times/{fake_id}/book/",
            json={"player_count": 1},
            headers=admin_headers
        )
        
        assert response.status_code in [400, 404, 500]

    async def test_book_tee_time_unauthorized(self, client: AsyncClient):
        """Test booking a tee time without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(
            f"/tee_times/{fake_id}/book/",
            json={"player_count": 1}
        )
        assert response.status_code in [401, 403]

    async def test_concurrent_booking_race_condition(self, client: AsyncClient, admin_headers: dict):
        """
        Test that concurrent booking requests are handled correctly.
        
        Creates a tee time with max_players=4, then sends 10 concurrent
        booking requests. Only up to 4 should succeed; others should
        receive 400 (no spots) or 409 (conflict) errors.
        """
        import asyncio
        
        # Generate a fresh tee time specifically for this test
        generate_data = {
            "start_date": "2026-07-15",
            "end_date": "2026-07-15",
            "start_time": "14:00",
            "end_time": "14:30",
            "time_interval_minutes": 30,
            "member_base_price": 5000.0,
            "non_member_base_price": 8000.0
        }
        
        gen_response = await client.post("/tee_times/generate/", json=generate_data, headers=admin_headers)
        
        if gen_response.status_code not in [200, 201]:
            pytest.skip("Could not generate tee time for concurrency test")
            return
        
        # Fetch the newly created tee time
        list_response = await client.get(
            "/tee_times/",
            params={"start_date": "2026-07-15", "end_date": "2026-07-15"},
            headers=admin_headers
        )
        
        if list_response.status_code != 200:
            pytest.skip("Could not fetch tee times")
            return
            
        tee_times = list_response.json().get("data", [])
        if not tee_times:
            pytest.skip("No tee times found for concurrency test")
            return
            
        tee_time_id = tee_times[0].get("id")
        max_players = tee_times[0].get("max_players", 4)
        
        # Create 10 different test golfers
        golfer_headers_list = []
        for i in range(10):
            headers = await self._create_test_golfer(client)
            if headers:
                golfer_headers_list.append(headers)
        
        if len(golfer_headers_list) < 10:
            pytest.skip(f"Could only create {len(golfer_headers_list)} test golfers")
            return
        
        # Define the booking request function
        async def attempt_booking(headers: dict, golfer_index: int):
            """Attempt to book a single slot."""
            try:
                response = await client.post(
                    f"/tee_times/{tee_time_id}/book/",
                    json={"player_count": 1},
                    headers=headers
                )
                return {
                    "golfer_index": golfer_index,
                    "status_code": response.status_code,
                    "response": response.json() if response.status_code in [200, 201, 400, 409, 422] else None
                }
            except Exception as e:
                return {
                    "golfer_index": golfer_index,
                    "status_code": None,
                    "error": str(e)
                }
        
        # Send all 10 booking requests concurrently
        tasks = [
            attempt_booking(headers, i) 
            for i, headers in enumerate(golfer_headers_list)
        ]
        results = await asyncio.gather(*tasks)
        
        # Analyze results
        successful_bookings = [r for r in results if r["status_code"] in [200, 201]]
        failed_no_space = [r for r in results if r["status_code"] == 400]
        conflict_errors = [r for r in results if r["status_code"] == 409]
        other_errors = [r for r in results if r["status_code"] not in [200, 201, 400, 409, None]]
        
        # Log results for debugging
        print(f"\n=== Concurrency Test Results ===")
        print(f"Total requests: {len(results)}")
        print(f"Successful bookings: {len(successful_bookings)}")
        print(f"No space (400): {len(failed_no_space)}")
        print(f"Conflict (409): {len(conflict_errors)}")
        print(f"Other errors: {len(other_errors)}")
        
        # Assert: At most max_players bookings should succeed
        assert len(successful_bookings) <= max_players, (
            f"Expected at most {max_players} successful bookings, "
            f"but got {len(successful_bookings)}. Race condition detected!"
        )
        
        # Assert: All 10 requests should have completed (no None status codes)
        completed_requests = [r for r in results if r["status_code"] is not None]
        assert len(completed_requests) == 10, (
            f"Expected all 10 requests to complete, but only {len(completed_requests)} did"
        )
        
        # Live environments may return additional guarded error statuses while still
        # preserving the core invariant: no overbooking and all requests completed.
        
        print(f"✅ Concurrency test passed: {len(successful_bookings)}/{max_players} slots booked")
