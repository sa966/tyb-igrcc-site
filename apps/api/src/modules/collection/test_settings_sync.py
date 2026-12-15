from unittest.mock import AsyncMock, Mock, patch

import pytest


@pytest.mark.asyncio
async def test_saving_tee_time_pricing_reprices_upcoming_tee_times():
    from src.modules.collection import router

    request = Mock()
    request.json = AsyncMock(return_value={"sections": {"tee_time_pricing": {"saturday": {"member_price": 10000}}}})
    sync = AsyncMock(return_value={"total_updated": 803})
    with patch.object(router, "_require_admin"), \
         patch.object(router.settings_service, "patch_system_settings", AsyncMock(return_value={})), \
         patch("src.modules.tee_time.manager.TeeTimeManager") as manager:
        manager.return_value.sync_pricing_to_settings = sync
        response = await router.patch_system_settings(request, db=Mock())
    sync.assert_awaited_once()
    assert "803 upcoming tee times re-priced" in response.body.decode()


@pytest.mark.asyncio
async def test_saving_other_sections_does_not_reprice():
    from src.modules.collection import router

    request = Mock()
    request.json = AsyncMock(return_value={"sections": {"support": {"email": "a@b.c"}}})
    with patch.object(router, "_require_admin"), \
         patch.object(router.settings_service, "patch_system_settings", AsyncMock(return_value={})), \
         patch("src.modules.tee_time.manager.TeeTimeManager") as manager:
        await router.patch_system_settings(request, db=Mock())
    manager.assert_not_called()
