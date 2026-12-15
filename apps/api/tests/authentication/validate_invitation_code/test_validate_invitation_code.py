"""
Integration tests for POST /auth/validate-invitation-code endpoint.
"""
import pytest
import uuid
import json
import asyncpg
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient
from decouple import config as decouple_config, UndefinedValueError


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestValidateInvitationCode:
    """Test validate invitation code endpoint."""

    async def test_validate_code_success(self, client: AsyncClient):
        """
        Test successful invitation code validation.
        Uses direct DB connection to seed data.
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

        # Connect to DB directly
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
            import random, string
            suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            otp = f"{suffix}" 
            
            expires_at = datetime.now(timezone.utc) + timedelta(days=1)
            
            email = f"validate_{suffix}@example.com"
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
            data = {"invitation_code": otp}
            response = await client.post("/auth/validate-invitation-code/", json=data)
            
            assert response.status_code == 200
            result = response.json()
            assert result["message"] == "Invitation code validated successfully"
            # Response may use camelCase or snake_case depending on serialization
            round_name = result["data"].get("roundName") or result["data"].get("round_name")
            assert round_name == "Test Round Guest"
            
        finally:
            await conn.close()

    async def test_validate_code_invalid(self, client: AsyncClient):
        """Test validate with invalid code."""
        data = {"invitation_code": "INVALID"}
        response = await client.post("/auth/validate-invitation-code/", json=data)
        assert response.status_code in [400, 404]

    async def test_validate_code_missing(self, client: AsyncClient):
        """Test validate with missing code."""
        response = await client.post("/auth/validate-invitation-code/", json={})
        assert response.status_code in [400, 422]
