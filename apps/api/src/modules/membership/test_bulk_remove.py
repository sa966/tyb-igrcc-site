from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

from src.modules.membership import router

ADMIN = {"sub": "a", "account_type": "admin"}
ID = "550e8400-e29b-41d4-a716-446655440001"


def _request(body):
    req = Mock()
    req.json = AsyncMock(return_value=body)
    return req


async def test_bulk_remove_deletes_only_membership_rows():
    db = Mock()
    db.select = AsyncMock(return_value=[{"account_id": ID}, {"account_id": ID}])
    with patch.object(router.MembershipManager, "__init__", lambda self, d: setattr(self, "auth", Mock())):
        res = await router.bulk_remove_membership(_request({"account_ids": [ID, ID]}), db=db, current_user=ADMIN)
    sql, params = db.select.await_args.args
    assert sql.startswith("DELETE FROM account_memberships") and params == ([ID],)
    assert b'"members":1' in res.body and b'"memberships_removed":2' in res.body


@pytest.mark.parametrize("body", [{"account_ids": []}, {"account_ids": ["not-a-uuid"]}])
async def test_bulk_remove_rejects_empty_or_bad_ids(body):
    db = Mock()
    db.select = AsyncMock()
    with patch.object(router.MembershipManager, "__init__", lambda self, d: setattr(self, "auth", Mock())):
        with pytest.raises(HTTPException) as exc:
            await router.bulk_remove_membership(_request(body), db=db, current_user=ADMIN)
    assert exc.value.status_code == 400
    db.select.assert_not_awaited()
