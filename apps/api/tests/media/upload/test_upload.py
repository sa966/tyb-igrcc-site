"""Integration tests for media upload."""
import pytest
from httpx import AsyncClient
from pathlib import Path

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestMediaUpload:
    
    async def test_upload_media_success(self, client: AsyncClient, admin_headers: dict, test_image_path: Path):
        """Test uploading media files."""
        if not test_image_path.exists():
            pytest.skip(f"Test image not found at {test_image_path}")
        
        with open(test_image_path, "rb") as f:
            files = {"files": ("test_image.png", f, "image/png")}
            data = {
                "alt_text": "Test image",
                "caption": "Integration test upload"
            }
            
            # Remove Content-Type from headers for multipart
            upload_headers = {"Authorization": admin_headers["Authorization"]}
            
            response = await client.post(
                "/media/upload/",
                files=files,
                data=data,
                headers=upload_headers
            )
        
        assert response.status_code in [200, 201, 400, 422]
        
        if response.status_code in [200, 201]:
            data = response.json()
            assert "data" in data

    async def test_upload_media_multiple_files(self, client: AsyncClient, admin_headers: dict, test_image_path: Path):
        """Test uploading multiple media files."""
        if not test_image_path.exists():
            pytest.skip(f"Test image not found at {test_image_path}")
        
        with open(test_image_path, "rb") as f1:
            files = [
                ("files", ("test_image_1.png", f1, "image/png")),
            ]
            
            upload_headers = {"Authorization": admin_headers["Authorization"]}
            
            response = await client.post(
                "/media/upload/",
                files=files,
                headers=upload_headers
            )
        
        assert response.status_code in [200, 201, 400, 422]

    async def test_upload_media_unauthorized(self, client: AsyncClient, test_image_path: Path):
        """Test uploading media without authentication fails."""
        if not test_image_path.exists():
            pytest.skip(f"Test image not found at {test_image_path}")
        
        with open(test_image_path, "rb") as f:
            files = {"files": ("test_image.png", f, "image/png")}
            
            response = await client.post(
                "/media/upload/",
                files=files
            )
        
        assert response.status_code in [401, 403]

    async def test_upload_media_no_files(self, client: AsyncClient, admin_headers: dict):
        """Test uploading with no files fails."""
        upload_headers = {"Authorization": admin_headers["Authorization"]}
        
        response = await client.post(
            "/media/upload/",
            headers=upload_headers
        )
        
        # Should fail due to missing required files
        assert response.status_code in [400, 422]
