
import pytest
import uuid
import pandas as pd
import io
import random
from httpx import AsyncClient

@pytest.mark.asyncio
@pytest.mark.integration
async def test_tybid_sequential_per_letter(client: AsyncClient, test_db, admin_headers):
    """
    Test that TYB IDs are generated sequentially PER LETTER.
    Note: The service sorts by last name before generation.
    """
    unique_suffix = str(uuid.uuid4())[:8]
    
    # Use prefixes that are less likely to be in the DB to prove start at 001
    prefix_a = 'Y' # Yellow
    prefix_b = 'K' # Kiwi
    
    # Ensure a clean slate for these prefixes
    await test_db.commit(f"DELETE FROM tybid_counters WHERE prefix IN ('{prefix_a}', '{prefix_b}')")
    await test_db.commit(f"DELETE FROM accounts WHERE tybid LIKE '{prefix_a}%' OR tybid LIKE '{prefix_b}%'")
    
    data = [
        {"first_name": "Yura", "last_name": "Yellow", "email": f"y1_{unique_suffix}@example.com", "status": "active"},
        {"first_name": "Karl", "last_name": "Kiwi", "email": f"k1_{unique_suffix}@example.com", "status": "active"},
        {"first_name": "Yara", "last_name": "Yams", "email": f"y2_{unique_suffix}@example.com", "status": "active"},
        {"first_name": "Kurt", "last_name": "Kale", "email": f"k2_{unique_suffix}@example.com", "status": "active"},
    ]
    
    df = pd.DataFrame(data)
    excel_io = io.BytesIO()
    df.to_excel(excel_io, index=False, engine='openpyxl')
    
    plan_res = await test_db.select("SELECT id FROM membership_plans WHERE is_active = true LIMIT 1")
    plan_id = str(plan_res[0]["id"])
    
    headers = admin_headers.copy()
    headers.pop("Content-Type", None)
    
    response = await client.post(
        "/memberships/import/?format=excel",
        files={"file": ("tybid_test.xlsx", excel_io.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"membership_plan_id": plan_id},
        headers=headers
    )
    
    assert response.status_code == 200
    
    # Fetch all generated TYBIDs
    emails = [d["email"] for d in data]
    res = await test_db.select("SELECT email, tybid FROM accounts WHERE email = ANY($1)", [emails])
    tybid_map = {r["email"]: r["tybid"] for r in res}
    
    id_y1 = tybid_map[data[0]["email"]]
    id_k1 = tybid_map[data[1]["email"]]
    id_y2 = tybid_map[data[2]["email"]]
    id_k2 = tybid_map[data[3]["email"]]
    
    print(f"DEBUG: IDs generated: {id_y1}, {id_k1}, {id_y2}, {id_k2}")
    
    # Extract numbers
    num_y1 = int(id_y1[1:])
    num_k1 = int(id_k1[1:])
    num_y2 = int(id_y2[1:])
    num_k2 = int(id_k2[1:])
    
    # Prove independence: Both prefixes should have a '1' and a '2'
    y_nums = sorted([num_y1, num_y2])
    k_nums = sorted([num_k1, num_k2])
    
    assert y_nums == [1, 2], f"Y sequence should be [1, 2], got {y_nums}"
    assert k_nums == [1, 2], f"K sequence should be [1, 2], got {k_nums}"
    
    # Confirm prefixes are correct
    assert id_y1.startswith('Y')
    assert id_k1.startswith('K')

@pytest.mark.asyncio
@pytest.mark.integration
async def test_tybid_continuation(client: AsyncClient, test_db, admin_headers):
    """
    Test that TYB IDs continue from the highest existing ID for a prefix.
    """
    unique_suffix = str(uuid.uuid4())[:8]
    prefix = 'W' # Whale
    
    # 1. Clean up
    await test_db.commit(f"DELETE FROM tybid_counters WHERE prefix = '{prefix}'")
    await test_db.commit(f"DELETE FROM accounts WHERE tybid LIKE '{prefix}%'")
    
    # 2. Insert a high ID manually
    await test_db.commit(
        "INSERT INTO accounts (first_name, last_name, email, tybid) VALUES ($1, $2, $3, $4)",
        ["Existing", "Whale", f"w_existing_{unique_suffix}@example.com", f"{prefix}100"]
    )
    
    # 2. Import a new member with same prefix
    data = [
        {"first_name": "New", "last_name": "Whale", "email": f"w_new_{unique_suffix}@example.com", "status": "active"}
    ]
    
    df = pd.DataFrame(data)
    excel_io = io.BytesIO()
    df.to_excel(excel_io, index=False, engine='openpyxl')
    
    plan_res = await test_db.select("SELECT id FROM membership_plans WHERE is_active = true LIMIT 1")
    plan_id = str(plan_res[0]["id"])
    
    headers = admin_headers.copy()
    headers.pop("Content-Type", None)
    
    response = await client.post(
        "/memberships/import/?format=excel",
        files={"file": ("tybid_cont.xlsx", excel_io.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"membership_plan_id": plan_id},
        headers=headers
    )
    
    assert response.status_code == 200
    
    # 3. Verify the new ID is W101
    res = await test_db.select("SELECT tybid FROM accounts WHERE email = $1", [data[0]["email"]])
    new_tybid = res[0]["tybid"]
    
    print(f"DEBUG: New {prefix} ID generated: {new_tybid}")
    assert new_tybid == f"{prefix}101"
