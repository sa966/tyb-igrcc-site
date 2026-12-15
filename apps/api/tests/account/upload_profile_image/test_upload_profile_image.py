"""
Integration tests for upload_profile_image endpoint.
"""
from httpx import AsyncClient
from pathlib import Path
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_upload_profile_image_success(
        client: AsyncClient, golfer_headers: dict, test_image_path: Path
    ):
        """Test successful profile image upload."""
        headers = {k: v for k, v in golfer_headers.items() if k != "Content-Type"}
        with open(test_image_path, "rb") as f:
            files = {"files": ("test.png", f, "image/png")}
            response = await client.post(
                "/accounts/profile/upload/", files=files, headers=headers
            )
        assert response.status_code in [200, 201]


async def test_upload_profile_image_unauthorized(client: AsyncClient, test_image_path: Path):
        """Test upload without auth fails."""
        with open(test_image_path, "rb") as f:
            files = {"files": ("test.png", f, "image/png")}
            response = await client.post("/accounts/profile/upload/", files=files)
        assert response.status_code in [401, 403]


