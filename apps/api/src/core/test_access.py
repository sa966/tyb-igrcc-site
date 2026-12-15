from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from src.core.access import ALL, has_access, load_access, require_access, require_admin


def test_levels_and_any_of():
    u = {"account_type": "staff", "permissions": {"memberships": "view", "accounts": "manage"}}
    assert has_access(u, "memberships", "view") and not has_access(u, "memberships", "manage")
    assert has_access(u, "accounts", "view")  # manage implies view
    assert has_access(u, ["wallet", "accounts"], "manage")
    assert not has_access(u, "wallet")
    with pytest.raises(HTTPException) as e:
        require_access(u, "memberships", "manage")
    assert e.value.status_code == 403


def test_admin_has_everything_and_allow_lets_phone_flows_through():
    assert has_access({"account_type": "admin", "permissions": ALL}, "settings", "manage")
    require_access({"account_type": "starter", "permissions": {}}, "starter", "manage", allow=("starter",))
    with pytest.raises(HTTPException):
        require_admin({"account_type": "staff", "permissions": ALL})


def test_users_without_loaded_permissions_get_builtin_role():
    assert has_access({"account_type": "dev"}, "tee_times", "manage")
    assert not has_access({"account_type": "staff"}, "wallet")
    assert has_access({"account_type": "marshal"}, "rounds") and not has_access({"account_type": "marshal"}, "rounds", "manage")
    assert not has_access({"account_type": "golfer"}, "accounts")


async def test_load_access_reads_role_rows():
    db = Mock()
    db.select = AsyncMock(return_value=[
        {"account_type": "staff", "role_id": "r1", "role_name": "Front desk", "resource": "memberships", "level": "view"},
        {"account_type": "staff", "role_id": "r1", "role_name": "Front desk", "resource": "starter", "level": "manage"},
        {"account_type": "staff", "role_id": "r1", "role_name": "Front desk", "resource": "bogus", "level": "manage"},
    ])
    access = await load_access(db, "a1")
    assert access == {"account_type": "staff", "role_id": "r1", "role_name": "Front desk",
                      "permissions": {"memberships": "view", "starter": "manage"}}
    db.select = AsyncMock(return_value=[{"account_type": "admin", "role_id": None, "role_name": None, "resource": None, "level": None}])
    assert (await load_access(db, "a2"))["permissions"] == ALL
    db.select = AsyncMock(return_value=[])
    assert await load_access(db, "nobody") is None
