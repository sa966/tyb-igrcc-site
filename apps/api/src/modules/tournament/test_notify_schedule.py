"""notify_registrants_schedule: players are told their tee time + tee, marshals are
told their hole(s); registrants without a schedule (no tee time / no assigned hole)
are skipped, not notified."""
from unittest.mock import AsyncMock

import pytest

from src.modules.tournament.manager import TournamentManager

pytestmark = pytest.mark.asyncio

T_ID = "123e4567-e89b-12d3-a456-426614174000"


def _manager(mock_db, rows):
    manager = TournamentManager(mock_db)
    svc = manager.service
    svc.repository.get_tournament_details = AsyncMock(return_value={"name": "40th RC"})
    svc.db.select = AsyncMock(return_value=rows)
    svc.notification_service.publish_user_notification = AsyncMock()
    return manager


async def test_schedule_notifies_players_and_marshals_skips_unscheduled(mock_db):
    rows = [
        {"id": "r1", "account_id": "a1", "registration_role": "player",
         "registration_metadata": {"tee": 1, "tee_time": "6:00 AM", "group": "6:00 AM"}, "holes": None},
        {"id": "r2", "account_id": "a2", "registration_role": "marshal",
         "registration_metadata": {}, "holes": [9, 10]},
        {"id": "r3", "account_id": "a3", "registration_role": "marshal",
         "registration_metadata": {}, "holes": None},            # no hole -> skip
        {"id": "r4", "account_id": "a4", "registration_role": "player",
         "registration_metadata": {}, "holes": None},            # no tee time -> skip
    ]
    manager = _manager(mock_db, rows)
    result = await manager.notify_registrants_schedule(T_ID, actor_account_id="admin")

    assert result == {"players_notified": 1, "marshals_notified": 1, "skipped": 2}

    calls = {c.kwargs["user_id"]: c.kwargs for c in
             manager.service.notification_service.publish_user_notification.await_args_list}
    assert set(calls) == {"a1", "a2"}
    assert calls["a1"]["notification_type"] == "tournament_tee_time"
    assert "6:00 AM" in calls["a1"]["message"] and "1st Tee" in calls["a1"]["message"]
    assert calls["a2"]["notification_type"] == "tournament_marshal_duty"
    assert "Hole 9, Hole 10" in calls["a2"]["message"]


async def test_schedule_tee_label_for_back_nine(mock_db):
    rows = [{"id": "r1", "account_id": "a1", "registration_role": "player",
             "registration_metadata": {"tee": 10, "tee_time": "6:10 AM"}, "holes": None}]
    manager = _manager(mock_db, rows)
    await manager.notify_registrants_schedule(T_ID, actor_account_id="admin")
    msg = manager.service.notification_service.publish_user_notification.await_args.kwargs["message"]
    assert "10th Tee (Back 9)" in msg
