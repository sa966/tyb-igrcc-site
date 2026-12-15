
import pytest
import uuid
import pandas as pd
import io
from httpx import AsyncClient

@pytest.mark.asyncio
@pytest.mark.integration
async def test_import_membership_duplicates(client: AsyncClient, test_db, admin_headers):
    """
    Test that the import process handles duplicate memberships for the same person and year
    within the same file, and against existing records in the database.
    """
    unique_suffix = str(uuid.uuid4())[:8]
    email = f"duplicate_{unique_suffix}@example.com"
    
    # 1. First, import a member with a membership for 2022
    data1 = [
        {
            "first_name": "Dup",
            "last_name": "Test",
            "email": email,
            2022: "active"
        }
    ]
    
    df1 = pd.DataFrame(data1)
    excel_io1 = io.BytesIO()
    df1.to_excel(excel_io1, index=False, engine='openpyxl')
    
    plan_res = await test_db.select("SELECT id FROM membership_plans WHERE is_active = true LIMIT 1")
    plan_id = str(plan_res[0]["id"])
    
    headers = admin_headers.copy()
    headers.pop("Content-Type", None)
    
    # First Import
    resp1 = await client.post(
        "/memberships/import/?format=excel",
        files={"file": ("d1.xlsx", excel_io1.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"membership_plan_id": plan_id},
        headers=headers
    )
    assert resp1.status_code == 200
    assert resp1.json()["data"]["created"] == 1
    assert resp1.json()["data"]["created_memberships"] == 1

    # 2. Second, import the SAME member again in a file that has TWO rows for them for 2022
    # This tests BOTH DB-collision check and internal-to-file collision check.
    data2 = [
        {
            "first_name": "Dup",
            "last_name": "Test",
            "email": email,
            2022: "unpaid" # Different status, should be updated or ignored if active exists
        },
        {
            "first_name": "Dup",
            "last_name": "Test",
            "email": email,
            2022: "active" # Same person, same year
        }
    ]
    
    df2 = pd.DataFrame(data2)
    excel_io2 = io.BytesIO()
    df2.to_excel(excel_io2, index=False, engine='openpyxl')
    
    # Second Import - this is where the UniqueViolationError used to happen
    resp2 = await client.post(
        "/memberships/import/?format=excel",
        files={"file": ("d2.xlsx", excel_io2.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"membership_plan_id": plan_id},
        headers=headers
    )
    
    # Debug print if failed
    if resp2.status_code != 200:
        print(f"DEBUG: Response error: {resp2.json()}")
        
    assert resp2.status_code == 200
    data_res = resp2.json()["data"]
    
    # Member exists, so updated = 1
    assert data_res["updated"] == 1
    # Membership for 2022 exists, so updatedMemberships = 1 (active status would stay active)
    assert data_res["updated_memberships"] == 1
    assert data_res["created_memberships"] == 0
    
    # Verify the check against DB constraints
    # key: (account_id, plan_id, 2022-01-01, 2022-12-31)
    # Check that only one membership exists for this account/year
    aid_res = await test_db.select("SELECT id FROM accounts WHERE email = $1", [email])
    aid = str(aid_res[0]["id"])
    
    count_res = await test_db.select(
        "SELECT count(*) FROM account_memberships WHERE account_id = $1 AND start_date = '2022-01-01'",
        [aid]
    )
    assert count_res[0]["count"] == 1
