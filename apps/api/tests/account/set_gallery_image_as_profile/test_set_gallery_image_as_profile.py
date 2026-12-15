"""
Integration tests for set_gallery_image_as_profile endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


from pathlib import Path

async def test_set_gallery_image_success(client: AsyncClient, golfer_headers: dict, test_image_path: Path):
        """Test setting gallery image as profile."""
        # 1. Upload
        headers = {k: v for k, v in golfer_headers.items() if k != "Content-Type"}
        with open(test_image_path, "rb") as f:
            files = {"files": ("test.png", f, "image/png")}
            resp = await client.post(
                "/accounts/gallery/upload/", files=files, headers=headers
            )
        assert resp.status_code in [200, 201]
        
        # Parse Response
        data = resp.json()
        if "data" in data and isinstance(data["data"], list):
             media_id = data["data"][0]["id"]
        elif "data" in data:
             media_id = data["data"]["id"]
        else:
             pytest.fail("Upload response incorrect")

        # 2. Set Profile
        data = {"media_id": media_id}
        response = await client.post(
            "/accounts/profile/set-gallery-image/", json=data, headers=golfer_headers
        )
        assert response.status_code == 200


async def test_set_gallery_image_unauthorized(client: AsyncClient):
        """Test set profile without auth fails."""
        response = await client.post("/accounts/profile/set-gallery-image/", json={})
        assert response.status_code in [401, 403]


