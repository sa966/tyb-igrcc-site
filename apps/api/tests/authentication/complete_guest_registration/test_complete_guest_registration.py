"""
Integration tests for POST /auth/complete-guest-registration endpoint.
"""
import pytest
import uuid
import json
import asyncpg
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient
from decouple import config as decouple_config, UndefinedValueError


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestCompleteGuestRegistration:
    """Test complete guest registration endpoint."""

    async def test_complete_guest_registration_invalid_code(self, client: AsyncClient):
        """Test registration with invalid invitation code."""
        data = {
            "invitation_code": "INVALID",
            "password": "GuestPass@1234"
        }
        response = await client.post("/auth/complete-guest-registration/", json=data)
        # Endpoint returns 201 on success.
        # Invalid code -> 404 (Not Found) or 400 (Bad Request)
        assert response.status_code in [400, 404]

    async def test_complete_guest_registration_missing_code(self, client: AsyncClient):
        """Test registration without invitation code."""
        data = {"password": "GuestPass@1234"}
        response = await client.post("/auth/complete-guest-registration/", json=data)
        assert response.status_code in [400, 422]

    async def test_complete_guest_registration_success(self, client: AsyncClient):
        """
        Test successful guest registration with valid invitation code.
        Uses direct DB connection to seed data visible to external app.
        """
        # Construct DB URL from env
        try:
            db_url = decouple_config("DATABASE_URL")
        except UndefinedValueError:
            db_user = decouple_config("DB_USER")
            db_password = decouple_config("DB_PASSWORD")
            db_name = decouple_config("DB_NAME")
            db_host = decouple_config("DB_HOST", default="localhost")
            db_port = decouple_config("DB_PORT", default="5432")
            db_url = f"postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"

        # Connect to DB directly to ensure data is committed and visible to the running app
        conn = await asyncpg.connect(db_url)
        try:
            # 1. Setup Data: GameFormat, Scorecard, Round
            gf_id = str(uuid.uuid4())
            await conn.execute(
                """INSERT INTO game_formats (id, name, format_type, scoring_type) 
                   VALUES ($1, $2, 'individual', 'stroke')
                   ON CONFLICT DO NOTHING""", 
                gf_id, f"TestFmt-{gf_id[:8]}"
            )
            
            sc_id = str(uuid.uuid4())
            await conn.execute(
                """INSERT INTO scorecards (id, name, hole_count, hole_type) 
                   VALUES ($1, $2, 18, 'full_18')
                   ON CONFLICT DO NOTHING""", 
                sc_id, f"TestCard-{sc_id[:8]}"
            )
            
            round_id = str(uuid.uuid4())
            await conn.execute(
                """INSERT INTO rounds (id, game_format_id, scorecard_id, name, start_date, hole_count) 
                   VALUES ($1, $2, $3, 'Test Round Guest', CURRENT_DATE, 18)""", 
                round_id, gf_id, sc_id
            )

            # 2. Setup Token
            # Generate random unique OTP to avoid collisions from previous runs
            import random, string
            suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            otp = f"{suffix}" 
            
            expires_at = datetime.now(timezone.utc) + timedelta(days=1)
            
            username = f"Guest{suffix}"
            email = f"guest_{suffix}@example.com"
            metadata = json.dumps({
                "round_id": round_id, 
                "email": email, 
                "is_new_guest": True,
                "green_fee_amount": 100.0
            })
            
            await conn.execute(
                """INSERT INTO verification_tokens (otp, token_type, is_used, expires_at, metadata) 
                   VALUES ($1, 'guest_invitation', false, $2, $3)""",
                otp, expires_at, metadata
            )

            # 3. Call Endpoint
            data = {
                "invitation_code": otp,
                "password": "Password123!",
                "first_name": "New",
                "last_name": "Guest",
                "username": username,
                "phone_number": "+2348012345678"
            }
            response = await client.post("/auth/complete-guest-registration/", json=data)
            assert response.status_code == 200
            result = response.json()
            assert result["message"] == "Guest registration completed successfully"
            assert "access_token" in result["data"]
            
        finally:
            await conn.close()
