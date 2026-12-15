
import pytest
import uuid
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_search_only_includes_members(client: AsyncClient, test_db, admin_headers):
    """
    Staff search on /memberships/accounts/?query= finds accounts even when they
    have no membership yet (intended since bfe7a1a: search uses a LEFT JOIN so
    staff can find a person before enrolling them), while the plain roster
    listing (no query) only contains accounts with a membership record.
    """
    
    # 1. Create a unique account WITHOUT membership
    unique_suffix = str(uuid.uuid4())[:8]
    username = f"searchtest_{unique_suffix}"
    email = f"searchtest_{unique_suffix}@example.com"
    first_name = f"SearchTestFirst_{unique_suffix}"
    last_name = f"SearchTestLast_{unique_suffix}"
    
    stmt = """
    INSERT INTO accounts (id, email, username, first_name, last_name, account_type, is_active, is_verified)
    VALUES ($1, $2, $3, $4, $5, 'golfer', true, true)
    RETURNING id
    """
    account_id = str(uuid.uuid4())
    await test_db.commit(stmt, [account_id, email, username, first_name, last_name])
    
    # 2. Search for this account using the query parameter: found, even
    # without a membership.
    response = await client.get(f"/memberships/accounts/?query={first_name}", headers=admin_headers)
    
    assert response.status_code == 200
    data = response.json()
    members = data.get("data", [])
    
    found = False
    for member in members:
        if member.get("account_id") == account_id:
            found = True
            break
            
    assert found, f"Staff search should find {first_name} even without a membership"

    # The roster listing (no search query) only lists people with a membership.
    roster = await client.get("/memberships/accounts/?page_size=1000", headers=admin_headers)
    assert roster.status_code == 200
    assert all(m.get("account_id") != account_id for m in roster.json().get("data", [])), (
        "Account without a membership must not appear in the roster listing"
    )

    # 3. Create a membership for this account and search again
    # First, get a plan
    plan_res = await test_db.select("SELECT id FROM membership_plans WHERE is_active = true LIMIT 1")
    if plan_res:
        plan_id = plan_res[0]["id"]
        # Create membership
        m_stmt = """
        INSERT INTO account_memberships (id, account_id, membership_plan_id, membership_number, status, start_date, end_date)
        VALUES ($1, $2, $3, $4, 'active', '2025-01-01', '2025-12-31')
        """
        await test_db.commit(m_stmt, [str(uuid.uuid4()), account_id, plan_id, f"TEST-{unique_suffix}"])
        
        # Search again
        response_re = await client.get(f"/memberships/accounts/?query={first_name}", headers=admin_headers)
        assert response_re.status_code == 200
        members_re = response_re.json().get("data", [])
        
        found_re = False
        for member in members_re:
            if member.get("account_id") == account_id:
                found_re = True
                break
        assert found_re, f"Account {first_name} should be found now that it has a membership"
