"""Staff alerts reach every active admin / staff account and never raise."""
from unittest.mock import AsyncMock, patch

import pytest

from src.services.staff_alerts import notify_staff

pytestmark = pytest.mark.asyncio


async def test_every_staff_account_is_notified_with_the_link():
    db = AsyncMock()
    db.select = AsyncMock(return_value=[{"id": "s1"}, {"id": "s2"}])
    with patch("src.services.notification.NotificationService") as service:
        service.return_value.publish_user_notification = AsyncMock()
        sent = await notify_staff(db, "member_request", "Asks to be added", "Ada Obi", "/memberships?tab=requests")
    assert sent == 2
    kwargs = service.return_value.publish_user_notification.await_args.kwargs
    assert kwargs["action_url"] == "/memberships?tab=requests" and kwargs["send_push"] is False


async def test_a_database_problem_does_not_raise():
    db = AsyncMock()
    db.select = AsyncMock(side_effect=RuntimeError("db down"))
    assert await notify_staff(db, "member_request", "t", "m") == 0
