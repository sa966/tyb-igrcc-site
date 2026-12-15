"""Integration tests for Import Members endpoint (POST /memberships/import/)."""

import json
import uuid

import pytest
from httpx import AsyncClient

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]


class TestImportMembers:

    async def test_import_json_success(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Test importing members with valid JSON data."""
        # First create a plan to use
        plan_data = {
            "plan_name": f"Import Test Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0,
        }
        plan_res = await client.post(
            "/memberships/plans/", json=plan_data, headers=admin_headers
        )
        if plan_res.status_code not in [200, 201]:
            pytest.skip("Failed to create plan")
        plan_id = plan_res.json()["data"]["id"]

        # Import member with JSON format
        import_data = {
            "members": [
                {
                    "first_name": f"Import{str(uuid.uuid4())[:4]}",
                    "last_name": "TestUser",
                    "email": f"import_{str(uuid.uuid4())[:8]}@example.com",
                    "membership_plan_id": plan_id,
                }
            ]
        }

        response = await client.post(
            "/memberships/import/?format=json",
            json=import_data,
            headers=admin_headers,
        )
        # Expecting 200 or 201 for success
        assert response.status_code in [
            200,
            201,
        ], f"Expected 2XX, got {response.status_code}: {response.text}"

    async def test_import_excel_file_required(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Test that excel format requires a file."""
        response = await client.post(
            "/memberships/import/?format=excel", headers=admin_headers
        )
        # Expecting 400 for validation error
        assert (
            response.status_code == 400
        ), f"Expected 400, got {response.status_code}: {response.text}"

    async def test_import_unauthorized(self, client: AsyncClient):
        """Test importing without auth."""
        import_data = {"members": []}
        response = await client.post("/memberships/import/", json=import_data)
        assert response.status_code in [401, 403]

    async def test_import_missing_members_array(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Test importing without members array."""
        response = await client.post(
            "/memberships/import/?format=json",
            json={"data": "invalid"},
            headers=admin_headers,
        )
        assert (
            response.status_code == 400
        ), f"Expected 400, got {response.status_code}: {response.text}"

    async def test_import_excel_success(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Test importing members with valid Excel file."""
        import os

        # Ensure 'Individual' plan exists as expected by the test file
        plan_data = {
            "plan_name": "Individual",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0,
            "is_active": True,
        }
        # Try to create it, ignore if it fails (might already exist)
        await client.post(
            "/memberships/plans/", json=plan_data, headers=admin_headers
        )

        file_path = "tests/files/test_import_members_new.xlsx"
        if not os.path.exists(file_path):
            pytest.skip(f"Test file {file_path} not found")

        # Remove Content-Type to allow httpx to set multipart boundary
        headers = admin_headers.copy()
        headers.pop("Content-Type", None)

        with open(file_path, "rb") as f:
            # Read file content into memory to avoid closed file issues
            content = f.read()

        files = {
            "file": (
                "test_import_members_new.xlsx",
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }

        response = await client.post(
            "/memberships/import/?format=excel", files=files, headers=headers
        )
        assert response.status_code in [
            200,
            201,
        ], f"Expected 2XX, got {response.status_code}: {response.text}"
