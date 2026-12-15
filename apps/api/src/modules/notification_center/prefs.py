"""
Per-category delivery switches, consulted by NotificationService on every
send. Kept free of service imports so the notification service can import it.
"""
from typing import Dict

from .templates import ALWAYS_DELIVERED_CATEGORIES, category_for_type


async def category_preference(db, account_id: str, notification_type: str) -> Dict[str, bool]:
    """Push / in-app switches for the category a notification type falls in.
    Account notices are always delivered; missing rows mean on."""
    category = category_for_type(notification_type)
    if category in ALWAYS_DELIVERED_CATEGORIES:
        return {"push": True, "in_app": True}
    rows = await db.select(
        "SELECT push, in_app FROM notification_preferences WHERE account_id = $1::uuid AND category = $2",
        (str(account_id), category),
    ) or []
    if not rows:
        return {"push": True, "in_app": True}
    return {"push": bool(rows[0]["push"]), "in_app": bool(rows[0]["in_app"])}
