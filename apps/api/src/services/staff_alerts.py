"""
Notify every active admin / staff account of something that needs them (a
membership request, a handicap request, an account deletion...): saved to
their notification bell and pushed live to an open admin console, which
shows it and plays the alert sound. Never raises: the member's request is
already saved.
"""
from typing import Any, Dict, Optional

from src import logger


async def notify_staff(
    db,
    notification_type: str,
    title: str,
    message: str,
    action_url: Optional[str] = None,
    data: Optional[Dict[str, Any]] = None,
) -> int:
    from src.services.notification import NotificationService

    try:
        rows = await db.select(
            "SELECT id FROM accounts WHERE account_type IN ('admin', 'staff') AND COALESCE(is_active, true) = true",
            (),
        )
    except Exception as exc:
        logger.error(f"staff alerts: could not load staff accounts for {notification_type}: {exc}")
        return 0
    service, sent = NotificationService(), 0
    for row in rows or []:
        try:
            await service.publish_user_notification(
                user_id=str(row["id"]),
                notification_type=notification_type,
                title=title,
                message=message,
                data=data or {},
                is_action_required=True,
                action_url=action_url,
                send_push=False,
                send_email=False,
            )
            sent += 1
        except Exception as exc:
            logger.error(f"staff alerts: failed to notify {row['id']} ({notification_type}): {exc}")
    return sent
