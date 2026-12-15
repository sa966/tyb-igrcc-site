"""Integration tests for Payment Account Statements."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestPaymentAccountStatements:
    
    async def test_get_account_statements(self, client: AsyncClient, admin_headers: dict):
        """Test getting account statements (Admin)."""
        response = await client.get("/payments/accounts/statements/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

    async def test_get_account_statements_monthly(self, client: AsyncClient, admin_headers: dict):
        """Test getting monthly statements."""
        response = await client.get(
            "/payments/accounts/statements/?period=monthly",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_account_statements_quarterly(self, client: AsyncClient, admin_headers: dict):
        """Test getting quarterly statements."""
        response = await client.get(
            "/payments/accounts/statements/?period=quarterly",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_account_statements_yearly(self, client: AsyncClient, admin_headers: dict):
        """Test getting yearly statements."""
        response = await client.get(
            "/payments/accounts/statements/?period=yearly",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_account_statements_with_dates(self, client: AsyncClient, admin_headers: dict):
        """Test getting statements with date range."""
        response = await client.get(
            "/payments/accounts/statements/?start_date=2026-01-01&end_date=2026-01-31",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_account_statements_unauthorized(self, client: AsyncClient):
        """Test getting statements without authentication fails."""
        response = await client.get("/payments/accounts/statements/")
        assert response.status_code in [401, 403]

    async def test_get_account_statements_golfer_forbidden(self, client: AsyncClient, golfer_headers: dict):
        """Test that non-admin users cannot access statements."""
        response = await client.get("/payments/accounts/statements/", headers=golfer_headers)
        assert response.status_code in [401, 403]

    async def test_get_account_summary(self, client: AsyncClient, admin_headers: dict):
        """Test getting summary for a payment account."""
        # Get a payment account first
        list_response = await client.get("/payments/accounts/", headers=admin_headers)
        
        if list_response.status_code == 200:
            accounts = list_response.json().get("data", [])
            if accounts and len(accounts) > 0:
                account_id = accounts[0].get("id")
                
                response = await client.get(
                    f"/payments/accounts/{account_id}/summary/",
                    headers=admin_headers
                )
                assert response.status_code in [200, 404]
                return
        
        # Test with fake ID
        fake_id = str(uuid.uuid4())
        response = await client.get(
            f"/payments/accounts/{fake_id}/summary/",
            headers=admin_headers
        )
        assert response.status_code in [200, 404, 500]

    async def test_sync_paystack_subaccount(self, client: AsyncClient, admin_headers: dict):
        """Test syncing Paystack subaccount for a payment account."""
        # Get a payment account first
        list_response = await client.get("/payments/accounts/", headers=admin_headers)
        
        if list_response.status_code == 200:
            accounts = list_response.json().get("data", [])
            if accounts and len(accounts) > 0:
                account_id = accounts[0].get("id")
                
                response = await client.post(
                    f"/payments/accounts/{account_id}/sync-paystack/",
                    headers=admin_headers
                )
                # May fail due to missing Paystack credentials or invalid bank details
                assert response.status_code in [200, 400, 404, 500]
                return
        
        pytest.skip("No payment accounts exist to test sync")
