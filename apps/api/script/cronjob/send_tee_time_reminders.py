import asyncio
import os
import sys

app_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
if app_root not in sys.path:
    sys.path.insert(0, app_root)

from src import database, logger
from src.services.cache import cache
from src.services.pubsub import redis_pubsub
from src.modules.tee_time.manager import TeeTimeManager
from src.services.settings_service import settings_service


async def should_run(job_name: str, interval_minutes: int) -> bool:
    if interval_minutes <= 0:
        return True
    if getattr(cache, "client", None) is None:
        return True
    key = f"cronjob:last_run:{job_name}"
    was_set = await cache.client.set(key, "1", ex=interval_minutes * 60, nx=True)
    return bool(was_set)


async def run() -> None:
    try:
        await database.initialize()
        await cache.connect()
        await redis_pubsub.connect()

        if not await settings_service.is_cronjob_enabled(
            "tee_time_reminders_enabled", default=True, force_refresh=True
        ):
            logger.info("send_tee_time_reminders cronjob disabled in system settings")
            return
        cron_settings = await settings_service.get_cronjob_settings(force_refresh=True)
        interval_minutes = int(cron_settings.get("tee_time_reminders_interval_minutes", 5))
        if not await should_run("tee_time_reminders", interval_minutes):
            logger.info(
                "send_tee_time_reminders skipped by interval guard interval_minutes=%s",
                interval_minutes,
            )
            return

        manager = TeeTimeManager(database)
        result = await manager.send_upcoming_tee_time_reminders()
        logger.info(f"send_upcoming_tee_time_reminders result: {result}")
    finally:
        try:
            await cache.disconnect()
        except Exception:
            pass
        try:
            await redis_pubsub.disconnect()
        except Exception:
            pass
        try:
            await database.close()
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(run())
