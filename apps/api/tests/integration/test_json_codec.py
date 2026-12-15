"""jsonb parameters must be stored as JSON objects whether the caller passes a
dict or already-encoded JSON text (the app's pool codec used to re-encode the
text into a jsonb *string*, hiding rows from `metadata->>'key'` lookups)."""
import json

import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.mark.parametrize("value", [{"account_id": "a1"}, json.dumps({"account_id": "a1"})])
async def test_jsonb_param_stored_as_object(test_db, value):
    rows = await test_db.select(
        "SELECT jsonb_typeof($1::jsonb) AS t, ($1::jsonb)->>'account_id' AS account_id",
        [value],
    )
    assert rows[0]["t"] == "object"
    assert rows[0]["account_id"] == "a1"


async def test_create_data_stores_metadata_as_object(test_db):
    """BaseManager.create_data pre-encodes dict values for jsonb columns."""
    from src.core.manager import BaseManager

    mgr = BaseManager(test_db)
    created = await mgr.create_data(
        "verification_tokens",
        {
            "otp": "CODEC1",
            "token_type": "guest_invitation",
            "expires_at": "2099-01-01T00:00:00+00:00",
            "metadata": {"round_id": "r1"},
        },
    )
    row = created[0] if isinstance(created, list) else created
    rows = await test_db.select(
        "SELECT jsonb_typeof(metadata) AS t, metadata->>'round_id' AS round_id FROM verification_tokens WHERE id = $1",
        [row["id"]],
    )
    assert rows[0]["t"] == "object"
    assert rows[0]["round_id"] == "r1"
