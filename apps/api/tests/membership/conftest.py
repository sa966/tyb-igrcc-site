"""
Membership test data helpers.

Tests used to rely on whatever members happened to be in the dev database
(demo seeds are only loaded for app.env local/dev/staging). These fixtures
create the rows a test needs inside the test's own (rolled-back) transaction,
straight in SQL so no Paystack call is involved.
"""
import uuid
from datetime import date

import pytest_asyncio


@pytest_asyncio.fixture
async def membership_plan(test_db) -> str:
    """An active membership plan; returns its id."""
    rows = await test_db.select(
        """
        INSERT INTO membership_plans (membership_type, plan_name, duration_months, base_price, is_active)
        VALUES ('individual', $1, 12, 50000, true)
        RETURNING id
        """,
        [f"Test Plan {uuid.uuid4().hex[:8]}"],
    )
    return str(rows[0]["id"])


@pytest_asyncio.fixture
async def make_member(test_db, membership_plan):
    """Factory: create an account with an active membership for this year.

    The BEFORE INSERT trigger assigns the membership number; the TYBID is
    issued in Python (as subscribe/import/manual creation do).
    Returns the account row (id, first_name, last_name, email, tybid,
    public_id, membership_number).
    """

    async def _make(first_name: str = "Test", last_name: str = "Member", **account_fields):
        from src.utils.identifiers import generate_tybid_batch

        suffix = uuid.uuid4().hex[:8]
        account_id = str(uuid.uuid4())
        email = account_fields.pop("email", f"member_{suffix}@example.com")
        tybid = (
            await generate_tybid_batch(test_db, [{"first_name": first_name, "last_name": last_name}])
        )[0]
        await test_db.commit(
            """
            INSERT INTO accounts (id, email, username, first_name, last_name, tybid, account_type, is_active, is_verified)
            VALUES ($1, $2, $3, $4, $5, $6, 'golfer', true, true)
            """,
            [account_id, email, f"member_{suffix}", first_name, last_name, tybid],
        )
        year = date.today().year
        await test_db.commit(
            """
            INSERT INTO account_memberships (account_id, membership_plan_id, status, start_date, end_date)
            VALUES ($1, $2, 'active', $3, $4)
            """,
            [account_id, membership_plan, date(year, 1, 1), date(year, 12, 31)],
        )
        rows = await test_db.select(
            """
            SELECT a.id, a.first_name, a.last_name, a.email, a.tybid, a.public_id,
                   a.membership_number
            FROM accounts a WHERE a.id = $1
            """,
            [account_id],
        )
        return dict(rows[0])

    return _make
