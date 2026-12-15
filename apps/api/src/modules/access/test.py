import pytest
from fastapi import HTTPException

from src.modules.access.router import _clean_permissions


def test_permissions_are_validated():
    assert _clean_permissions({"memberships": "view", "accounts": "manage", "wallet": "none", "dashboard": None}) == {
        "memberships": "view", "accounts": "manage"}
    with pytest.raises(HTTPException):
        _clean_permissions({"nope": "view"})
    with pytest.raises(HTTPException):
        _clean_permissions({"memberships": "edit"})
