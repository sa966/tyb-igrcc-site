"""Unit tests for live-score notification fan-out."""
import pytest

from unittest.mock import AsyncMock, patch

from src.modules.round.repository import RoundRepository
from src.services.notification import NotificationService


pytestmark = pytest.mark.asyncio


async def test_get_ongoing_rounds_only_incomplete(mock_db):
    mock_db.select = AsyncMock(
        return_value=[
            {"id": "r1", "name": "Sunday morning", "is_complete": False},
        ]
    )
    repo = RoundRepository(mock_db)
    rounds = await repo.get_ongoing_rounds(limit=20)
    assert rounds == [{"id": "r1", "name": "Sunday morning", "is_complete": False}]
    query = mock_db.select.call_args[0][0]
    assert "is_complete = false" in query.lower()


async def test_get_round_live_standings_calculates_totals(mock_db):
    mock_db.select = AsyncMock(
        return_value=[
            {
                "account_id": "a1",
                "name": "Alice",
                "gross": 36,
                "thru": 9,
                "par_played": 36,
            },
            {
                "account_id": "a2",
                "name": "Bob",
                "gross": 40,
                "thru": 9,
                "par_played": 36,
            },
        ]
    )
    repo = RoundRepository(mock_db)
    standings = await repo.get_round_live_standings("round-1")
    assert len(standings) == 2
    assert standings[0]["name"] == "Alice"
    assert standings[0]["gross"] == 36
    assert "status = 'active'" in mock_db.select.call_args[0][0]


async def test_notify_live_score_broadcast_sends_to_audience(mock_db):
    service = NotificationService()
    service.publish_user_notification = AsyncMock()

    result = await service.notify_live_score_broadcast(
        round_id="round-1",
        round_name="Sunday morning",
        standings=[
            {
                "account_id": "a1",
                "name": "Alice",
                "gross": 36,
                "thru": 9,
                "par_played": 36,
            }
        ],
        audience_account_ids=["u1", "u2", "u3"],
    )

    assert result["sent"] == 3
    assert result["failed"] == 0
    assert service.publish_user_notification.call_count == 3
    for call in service.publish_user_notification.call_args_list:
        kwargs = call.kwargs
        assert kwargs["notification_type"] == "live_score"
        assert kwargs["idempotency_key"] == "live_score:round-1"
        assert "Alice leads at 36 (E) through 9" in kwargs["message"]


async def test_notify_live_score_broadcast_no_standings(mock_db):
    service = NotificationService()
    service.publish_user_notification = AsyncMock()

    result = await service.notify_live_score_broadcast(
        round_id="round-1",
        round_name="Sunday morning",
        standings=[],
        audience_account_ids=["u1"],
    )

    assert result["sent"] == 1
    message = service.publish_user_notification.call_args.kwargs["message"]
    assert "No scores recorded yet." in message


async def test_notify_live_score_broadcast_tolerates_failure(mock_db):
    service = NotificationService()

    async def flaky(**kwargs):
        if kwargs.get("user_id") == "bad":
            raise RuntimeError("boom")
        return None

    service.publish_user_notification = AsyncMock(side_effect=flaky)

    result = await service.notify_live_score_broadcast(
        round_id="round-1",
        round_name="R",
        standings=[{"account_id": "a1", "name": "A", "gross": 5, "thru": 1, "par_played": 4}],
        audience_account_ids=["good", "bad"],
    )

    assert result["sent"] == 1
    assert result["failed"] == 1
