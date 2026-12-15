import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestExtractHandicaps:
    async def test_extract_handicaps_real_flow(
        self, client: AsyncClient, admin_headers: dict, make_member
    ):
        """Test final end-to-end flow with real test PDF."""
        # A member listed in the PDF ("EFFIONG OKON") so at least one row matches.
        await make_member(first_name="Effiong", last_name="Okon")
        # 1. Call endpoint with real PDF from tests/files/
        with open("tests/files/test_handicap_extraction.pdf", "rb") as f:
            content = f.read()

        files = {
            "file": (
                "test_handicap_extraction.pdf",
                content,
                "application/pdf",
            )
        }
        headers = admin_headers.copy()
        headers.pop("Content-Type", None)  # Important for multipart

        response = await client.post(
            "/memberships/extract-handicaps/", files=files, headers=headers
        )

        assert response.status_code == 200
        data = response.json()["data"]

        # Verify response structure
        assert "total_records" in data
        assert "processed" in data
        assert "updated" in data
        assert "not_found" in data

        # Based on previous logs, we know it finds many records
        assert data["total_records"] > 80
        assert data["updated"] > 0
        assert "EFFIONG OKON" not in data["not_found"]

        # Verify TIMOTHY MIKE UKANGEBE is in notFound (not a member in DB)
        assert "TIMOTHY MIKE UKANGEBE" in data["not_found"]
