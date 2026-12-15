import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestExtractHandicaps:
    async def test_extract_handicaps_counts(self, client: AsyncClient, admin_headers: dict):
        """Test final end-to-end flow and verify accurate counts."""
        with open("tests/files/test_handicap_extraction.pdf", "rb") as f:
            content = f.read()

        files = {
            "file": ("test_handicap_extraction.pdf", content, "application/pdf")
        }
        headers = admin_headers.copy()
        headers.pop("Content-Type", None)

        response = await client.post("/memberships/extract-handicaps/", files=files, headers=headers)
        
        assert response.status_code == 200
        data = response.json()["data"]
        
        # Verify accurate counts
        assert data["total_records"] > 0
        assert data["processed"] == data["total_records"]
        assert "not_found_count" in data
        assert data["not_found_count"] + data["updated"] + len(data.get("errors", [])) == data["total_records"]
        assert isinstance(data.get("notFound", []), list)
