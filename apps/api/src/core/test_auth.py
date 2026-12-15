"""
Tests for src/core/auth.py's role-check helpers.

core/auth.py had no test coverage at all before this file. Focused on the
two centralized boolean role checks (is_admin_or_staff,
is_admin_staff_or_starter) added while de-duplicating identical/near-
identical helpers that were previously copy-pasted across
tee_time/router.py, round/router.py, and membership/router.py -- see
tyb-platform/AUDIT.md B2.
"""
import pytest

from src.core.auth import Auth


pytestmark = pytest.mark.asyncio


@pytest.fixture
def auth_instance(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-auth-tests")
    return Auth()


async def test_is_admin_or_staff_true_for_admin(auth_instance):
    assert auth_instance.is_admin_or_staff({"account_type": "admin"}) is True


async def test_is_admin_or_staff_true_for_staff(auth_instance):
    assert auth_instance.is_admin_or_staff({"account_type": "staff"}) is True


async def test_is_admin_or_staff_false_for_golfer(auth_instance):
    assert auth_instance.is_admin_or_staff({"account_type": "golfer"}) is False


async def test_is_admin_or_staff_false_for_starter(auth_instance):
    # starter is intentionally excluded from this group -- see
    # is_admin_staff_or_starter for the group that includes it.
    assert auth_instance.is_admin_or_staff({"account_type": "starter"}) is False


async def test_is_admin_or_staff_case_insensitive(auth_instance):
    assert auth_instance.is_admin_or_staff({"account_type": "ADMIN"}) is True


async def test_is_admin_or_staff_handles_missing_account_type(auth_instance):
    assert auth_instance.is_admin_or_staff({}) is False


async def test_is_admin_or_staff_handles_non_dict_input(auth_instance):
    assert auth_instance.is_admin_or_staff(None) is False
    assert auth_instance.is_admin_or_staff("not-a-dict") is False


async def test_is_admin_staff_or_starter_true_for_starter(auth_instance):
    assert (
        auth_instance.is_admin_staff_or_starter({"account_type": "starter"})
        is True
    )


async def test_is_admin_staff_or_starter_false_for_golfer(auth_instance):
    assert (
        auth_instance.is_admin_staff_or_starter({"account_type": "golfer"})
        is False
    )


async def test_is_admin_staff_or_starter_case_insensitive(auth_instance):
    assert (
        auth_instance.is_admin_staff_or_starter({"account_type": "Starter"})
        is True
    )


async def test_require_permission_raises_for_disallowed_role(auth_instance):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        auth_instance.require_permission(
            {"account_type": "golfer"}, roles=["admin", "staff"]
        )
    assert exc_info.value.status_code == 403


async def test_require_permission_allows_matching_role(auth_instance):
    # Should not raise.
    auth_instance.require_permission(
        {"account_type": "admin"}, roles=["admin", "staff"]
    )


async def test_check_permission_returns_bool(auth_instance):
    assert (
        auth_instance.check_permission(
            {"account_type": "admin"}, roles=["admin", "staff"]
        )
        is True
    )
    assert (
        auth_instance.check_permission(
            {"account_type": "golfer"}, roles=["admin", "staff"]
        )
        is False
    )


# --- `dev` counts as staff (client decision) ---------------------------------


async def test_dev_is_admin_or_staff(auth_instance):
    assert auth_instance.is_admin_or_staff({"account_type": "dev"}) is True
    assert auth_instance.is_admin_staff_or_starter({"account_type": "dev"}) is True


async def test_require_permission_staff_list_admits_dev(auth_instance):
    auth_instance.require_permission({"account_type": "dev"}, roles=["admin", "staff"])
    assert auth_instance.check_permission({"account_type": "dev"}, roles=["staff"]) is True


async def test_require_permission_admin_only_still_rejects_dev(auth_instance):
    with pytest.raises(Exception):
        auth_instance.require_permission({"account_type": "dev"}, roles=["admin"])
    assert auth_instance.check_permission({"account_type": "dev"}, roles=["admin"]) is False


async def test_dev_may_open_admin_console_page(auth_instance):
    auth_instance.validate_page_access("admin", "dev")
