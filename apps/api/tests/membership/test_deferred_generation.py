
import pytest
import uuid
import re
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_deferred_identifier_generation(client: AsyncClient, test_db, admin_headers, membership_plan, stub_paystack):
    """
    Test that TYB ID and Membership Number are generated only on membership subscription
    and that TYB ID uses 3-digit padding via DB triggers.
    """
    
    # 1. Register a new user
    unique_suffix = str(uuid.uuid4())[:8]
    username = f"gentest_{unique_suffix}"
    email = f"gentest_{unique_suffix}@example.com"
    first_name = "Oluwatosin"
    last_name = "Bamgboye"
    
    signup_data = {
        "email": email,
        "username": username,
        "password": "Password123!",
        "first_name": first_name,
        "last_name": last_name,
        "account_type": "golfer"
    }
    
    # Call registration endpoint (client fixture already includes /api/v1)
    response = await client.post("/auth/register/", json={**signup_data, "accepted_terms": True})
    assert response.status_code == 200 # App returns 200 Ok(...) for registration
    data = response.json().get("data", {})
    account_id = data.get("account", {}).get("id")
    assert account_id is not None
    
    # 2. Verify account has NO tybid initially
    acc_res = await test_db.select("SELECT tybid FROM accounts WHERE id = $1", [account_id])
    assert acc_res[0]["tybid"] is None, "Account should not have a TYB ID immediately after registration"
    
    # 3. Subscribe to membership. Paying requires a verified email
    # (EMAIL_REQUIRED gate), so mark the new account verified first.
    await test_db.commit("UPDATE accounts SET is_verified = true WHERE id = $1", [account_id])
    plan_id = membership_plan
    
    subscription_data = {
        "account_id": str(account_id),
        "membership_plan_id": plan_id,
        "auto_renewal": False,
        "callback_url": "http://localhost:3000/callback"
    }
    
    # This call triggers the BEFORE INSERT trigger on account_memberships
    sub_response = await client.post("/memberships/subscribe/", json=subscription_data, headers=admin_headers)
    assert sub_response.status_code == 200, sub_response.text
    # Paystack (stubbed) was asked to initialise the payment.
    assert any(endpoint == "/transaction/initialize" for _, endpoint, _ in stub_paystack)
    
    # 4. Verify identifiers are generated via trigger
    # Check membership_number
    mem_res = await test_db.select("SELECT membership_number FROM account_memberships WHERE account_id = $1", [account_id])
    assert mem_res, "Membership record should exist"
    membership_number = mem_res[0]["membership_number"]
    assert membership_number.startswith("TYB"), f"Membership number {membership_number} should start with TYB"
    assert len(membership_number) > 3, "Membership number should be populated"
    
    # Check tybid on account (updated by trigger function)
    acc_res_after = await test_db.select("SELECT tybid FROM accounts WHERE id = $1", [account_id])
    tybid = acc_res_after[0]["tybid"]
    assert tybid is not None, "Account should have a TYB ID after membership subscription"
    assert tybid.startswith("B"), f"TYB ID {tybid} should start with 'B' for 'Bamgboye'"
    
    # Verify 3-digit padding (B001, B002, etc. - based on sequence)
    assert re.match(r"^B\d{3}$", tybid), f"TYB ID {tybid} should have 3-digit padding (e.g., B001)"
