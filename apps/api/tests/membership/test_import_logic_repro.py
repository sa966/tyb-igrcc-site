import pytest
from unittest.mock import MagicMock, AsyncMock
from src.modules.membership.service import MembershipService
from src.modules.membership.repository import MembershipRepository

@pytest.mark.asyncio
@pytest.mark.integration
async def test_import_existing_members_skips_empty_years():
    # Mock dependencies
    db = MagicMock()
    async def _select_side_effect(query, params=None):
        if "SELECT username FROM accounts WHERE username = ANY($1)" in query:
            return []
        if "nextval('membership_seq')" in query:
            count = int((params or [0])[0])
            return [{"nextval": i + 1} for i in range(count)]
        return []
    db.select = AsyncMock(side_effect=_select_side_effect)
    
    # Setup db.transaction() context manager
    connection_mock = AsyncMock()
    connection_mock.fetch = AsyncMock(return_value=[])
    # When entering the outer transaction, return the connection mock
    db.transaction.return_value.__aenter__.return_value = connection_mock
    
    # Allow connection_mock.transaction() to return an async context manager
    nested_cm = AsyncMock()
    nested_cm.__aenter__.return_value = None
    nested_cm.__aexit__.return_value = None
    connection_mock.transaction = MagicMock(return_value=nested_cm)

    service = MembershipService(db)
    service.repository = AsyncMock(spec=MembershipRepository)
    
    # Mock repository methods
    service.repository.get_active_membership_plans.return_value = [{"id": "plan1", "membership_type": "individual", "plan_name": "Individual", "duration_months": 12}]
    service.repository.find_or_create_account.return_value = {"id": "acc1", "_newly_created": True}
    service.repository.create_membership_for_year.return_value = {"id": "mem1", "updated": False}
    service.repository.backfill_missing_tybids = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    service._infer_membership_plan_id = AsyncMock(return_value="plan1")

    # Data with empty year
    # 2022: paid, 2023: empty, 2024: paid
    members_data = [
        {
            "email": "test@example.com",
            "first_name": "Test", 
            "last_name": "User",
            "membership_plan_id": "plan1",
            2022: "paid",
            2023: "",
            2024: "paid",
            2025: "nan",
            2026: "   ",
            2027: "none"
        }
    ]

    await service.import_existing_members(members_data)

    # Verify empty year values are never turned into membership writes.
    calls = service.repository.create_membership_for_year.call_args_list
    print(f"Calls: {calls}")
    
    years_called = [c.args[2] for c in calls]
    statuses_called = [c.args[3] for c in calls]

    assert 2023 not in years_called
    assert 2025 not in years_called
    assert 2026 not in years_called
    assert 2027 not in years_called
    
    # Verify statuses
    for year, status in zip(years_called, statuses_called):
        if year in [2022, 2024]:
             assert status == "paid"
        elif year in [2023, 2025, 2026, 2027]:
             assert status is None

if __name__ == "__main__":
    import asyncio
    asyncio.run(test_import_existing_members_skips_empty_years())
