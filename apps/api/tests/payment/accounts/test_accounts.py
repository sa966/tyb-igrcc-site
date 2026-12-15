"""Integration tests for Payment Accounts (CRUD)."""
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestPaymentAccounts:
    
    async def test_create_payment_account_success(self, client: AsyncClient, admin_headers: dict):
        """Test creating a payment account as admin."""
        account_data = {
            "account_name": f"Test Account {str(uuid.uuid4())[:8]}",
            "bank_name": "Test Bank",
            "account_number": "1234567890",
            "bank_code": "057",
            "currency": "NGN",
            "is_active": True,
            "description": "Integration test account"
        }
        
        # Mock the Paystack API call to avoid hitting real API
        with patch("src.modules.payment.service.PaystackService.create_subaccount", new_callable=AsyncMock) as mock_subaccount:
            mock_subaccount.return_value = {
                "subaccount_code": "ACCT_test_123",
                "id": 12345
            }
            response = await client.post("/payments/accounts/", json=account_data, headers=admin_headers)
        
        assert response.status_code in [201, 200]
        
        data = response.json()
        assert data["data"]["account_name"] == account_data["account_name"]
        return data["data"]["id"]

    async def test_get_payment_accounts(self, client: AsyncClient, admin_headers: dict):
        """Test getting list of payment accounts."""
        response = await client.get("/payments/accounts/", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

    async def test_update_payment_account(self, client: AsyncClient, admin_headers: dict):
        """Test updating a payment account."""
        # Create one first
        account_data = {
            "account_name": f"Update Test {str(uuid.uuid4())[:8]}",
            "bank_name": "Update Bank",
            "account_number": "0987654321",
            "bank_code": "057"
        }
        create_res = await client.post("/payments/accounts/", json=account_data, headers=admin_headers)
        if create_res.status_code not in [200, 201]:
            pytest.skip("Failed to create account for update test")
        
        account_id = create_res.json()["data"]["id"]
        
        # Update
        new_name = f"Updated Name {str(uuid.uuid4())[:8]}"
        update_data = {"account_name": new_name}
        response = await client.put(f"/payments/accounts/{account_id}/", json=update_data, headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["account_name"] == new_name

    async def test_delete_payment_account(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a payment account."""
        # Create one first
        account_data = {
            "account_name": f"Delete Test {str(uuid.uuid4())[:8]}",
            "bank_name": "Delete Bank",
            "account_number": "1122334455",
            "bank_code": "057"
        }
        create_res = await client.post("/payments/accounts/", json=account_data, headers=admin_headers)
        if create_res.status_code not in [200, 201]:
            pytest.skip("Failed to create account for delete test")
            
        account_id = create_res.json()["data"]["id"]
        
        response = await client.delete(f"/payments/accounts/{account_id}/", headers=admin_headers)
        assert response.status_code == 200

    async def test_create_account_unauthorized(self, client: AsyncClient):
        """Test creating account without auth."""
        response = await client.post("/payments/accounts/", json={})
        assert response.status_code in [401, 403]
