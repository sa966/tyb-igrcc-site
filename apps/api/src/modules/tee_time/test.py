"""
Tests for tee_time module.
"""
import json
import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock, Mock, patch
from datetime import date, time, datetime, timedelta, timezone
from decimal import Decimal
from oguild.response import Error

from src.modules.tee_time.manager import TeeTimeManager


pytestmark = pytest.mark.asyncio


# Manager tests
async def test_send_upcoming_tee_time_reminders(mock_db):
    import uuid
    manager = TeeTimeManager(mock_db)
    account_id = "123e4567-e89b-12d3-a456-426614174000"
    booking_id = "123e4567-e89b-12d3-a456-426614174001"
    tee_time_id = "123e4567-e89b-12d3-a456-426614174002"
    upcoming = [{
        "booking_id": booking_id,
        "account_id": account_id,
        "tee_time_id": tee_time_id,
        "tee_date": date.today(),
        "tee_time": time(10, 0),
    }]
    mock_db.select = AsyncMock(return_value=upcoming)
    # Mock get_data to return account data
    # Mock get_data to return account data
    with patch.object(manager.service.repository, "get_data", return_value={"id": account_id, "email": "test@example.com", "first_name": "Test"}):
        with patch("src.modules.tee_time.service.cache") as mock_cache:
            mock_cache.client.set = AsyncMock(return_value=True)
            with patch.object(manager.service.notification_service, "publish_user_notification", new_callable=AsyncMock) as mock_publish:
                result = await manager.send_upcoming_tee_time_reminders()
                assert result is not None
                assert "total" in result
                assert mock_publish.await_count >= 1


# Obsolete tests for private method _is_member which no longer exists on manager
# async def test_is_member_true(mock_db, sample_account_id):
#     manager = TeeTimeManager(mock_db)
#     manager.db.select = AsyncMock(return_value=[{"id": "m1"}])  # Active membership found
#     
#     result = await manager._is_member(sample_account_id)
#     assert result is True
# 
# 
# async def test_is_member_false(mock_db, sample_account_id):
#     manager = TeeTimeManager(mock_db)
#     manager.db.select = AsyncMock(return_value=[])  # No active membership
#     
#     result = await manager._is_member(sample_account_id)
#     assert result is False


async def test_get_data_tee_times(mock_db):
    manager = TeeTimeManager(mock_db)
    tee_times_data = [
        {"id": "123e4567-e89b-12d3-a456-426614174001", "tee_date": date.today(), "tee_time": time(10, 0)},
        {"id": "123e4567-e89b-12d3-a456-426614174002", "tee_date": date.today(), "tee_time": time(11, 0)}
    ]
    
    manager.db.select = AsyncMock(side_effect=[
        [{"total": 2}],  # Count query
        tee_times_data  # Data query
    ])
    manager._get_count = AsyncMock(return_value=2)
    
    result = await manager.get_data("tee_times", filters={})
    assert result is not None
    assert "data" in result


async def test_get_account_bookings_success(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    bookings_data = [
        {"id": "123e4567-e89b-12d3-a456-426614174001", "account_id": sample_account_id, "tee_date": date.today(), "tee_time": time(10, 0)}
    ]
    
    manager.db.select = AsyncMock(side_effect=[
        [{"total": 1}],  # Count query
        bookings_data  # Data query
    ])
    manager._get_count = AsyncMock(return_value=1)
    
    result = await manager.get_account_bookings({"account_id": sample_account_id})
    assert result is not None
    assert "data" in result


async def test_generate_tee_times_success(mock_db):
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    payload = {
        "start_date": "2024-01-02",
        "end_date": "2024-01-02",
        "start_time": "08:00",
        "end_time": "10:00",
        "time_interval_minutes": 30,
        "member_base_price": 1000.0,
        "non_member_base_price": 2000.0
    }
    
    with patch.object(manager.service.repository, "insert_tee_times_skip_existing", return_value=5):
        result = await manager.generate_tee_times(payload)
        assert result["count"] == 5  # 08:00, 08:30, 09:00, 09:30, 10:00


async def test_get_existing_generation_dates(mock_db):
    manager = TeeTimeManager(mock_db)
    existing = [
        {"tee_date": date(2026, 8, 12)},
        {"tee_date": date(2026, 8, 14)},
    ]
    mock_db.select = AsyncMock(return_value=existing)

    result = await manager.get_existing_generation_dates(
        date(2026, 8, 11), date(2026, 8, 18)
    )

    assert result == [date(2026, 8, 12), date(2026, 8, 14)]


async def test_get_existing_generation_dates_empty(mock_db):
    manager = TeeTimeManager(mock_db)
    mock_db.select = AsyncMock(return_value=[])

    result = await manager.get_existing_generation_dates(
        date(2026, 8, 11), date(2026, 8, 18)
    )

    assert result == []


async def test_generate_tee_times_missing_params(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.generate_tee_times({"start_date": "2024-01-01"})
    assert exc_info.value.status_code == 400


async def test_generate_tee_times_invalid_interval(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    
    payload = {
        "start_date": "2024-01-01",
        "start_time": "08:00",
        "end_date": "2024-01-01",
        "end_time": "10:00",
        "time_interval_minutes": -5
    }
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.generate_tee_times(payload)
    assert exc_info.value.status_code == 400


async def test_generate_tee_times_negative_member_price(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)

    payload = {
        "start_date": "2024-01-01",
        "start_time": "08:00",
        "end_date": "2024-01-01",
        "end_time": "10:00",
        "time_interval_minutes": 30,
        "member_base_price": -100.0,
    }

    with pytest.raises(HTTPException) as exc_info:
        await manager.generate_tee_times(payload)
    assert exc_info.value.status_code == 400


async def test_generate_tee_times_discount_out_of_range(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)

    payload = {
        "start_date": "2024-01-01",
        "start_time": "08:00",
        "end_date": "2024-01-01",
        "end_time": "10:00",
        "time_interval_minutes": 30,
        "member_base_price": 1000.0,
        "non_member_base_price": 2000.0,
        "discount_percentage": 150.0,
    }

    with pytest.raises(HTTPException) as exc_info:
        await manager.generate_tee_times(payload)
    assert exc_info.value.status_code == 400


async def test_generate_tee_times_start_after_end(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)

    # End time before start time on same day
    payload = {
        "start_date": "2024-01-01",
        "start_time": "10:00",
        "end_date": "2024-01-01",
        "end_time": "09:00",
        "time_interval_minutes": 30,
    }

    with pytest.raises(HTTPException) as exc_info:
        await manager.generate_tee_times(payload)
    assert exc_info.value.status_code == 400


async def test_generate_tee_times_default_schedule_thursday(mock_db):
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    captured = {}

    async def _capture_create(data):
        captured["rows"] = data
        return len(data)

    payload = {
        "start_date": "2026-07-30",
        "end_date": "2026-07-30",
        "member_base_price": 1000.0,
        "non_member_base_price": 2000.0,
    }

    with patch.object(manager.service.repository, "insert_tee_times_skip_existing", side_effect=_capture_create):
        result = await manager.generate_tee_times(payload)

    # No Thursday 12:20 special case: the full 05:30-17:30 window.
    assert result["count"] == 73
    assert captured["rows"][0]["tee_time"] == time(5, 30)
    assert captured["rows"][-1]["tee_time"] == time(17, 30)
    assert captured["rows"][0]["duration_minutes"] == 10
    assert captured["rows"][0]["name"] == "Tee Time 05:30"
    assert all(row["notes"] is None for row in captured["rows"])
    assert captured["rows"][0]["category"] == "regular"
    assert captured["rows"][0]["is_system_generated"] is True
    assert captured["rows"][0]["is_manual_override"] is False


async def test_generate_tee_times_default_schedule_saturday_marks_kitty(mock_db):
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    captured = {}

    async def _capture_create(data):
        captured["rows"] = data
        return len(data)

    payload = {
        "start_date": "2026-08-01",
        "end_date": "2026-08-01",
        "member_base_price": 1000.0,
        "non_member_base_price": 2000.0,
    }

    with patch.object(manager.service.repository, "insert_tee_times_skip_existing", side_effect=_capture_create):
        result = await manager.generate_tee_times(payload)

    assert result["count"] == 73
    kitty_slot = next(
        row for row in captured["rows"] if row["tee_time"] == time(15, 0)
    )
    assert kitty_slot["name"] == "Kitty 3:00"
    assert kitty_slot["category"] == "kitty"
    assert kitty_slot["notes"] == "Kitty 3:00"


async def test_generate_tee_times_uses_day_of_week_pricing_and_skips_closed_day(mock_db):
    """No explicit price in the payload -> fall back to per-weekday settings,
    and a closed day (Monday) generates nothing for that date."""
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    captured = {}

    async def _capture_create(data):
        captured["rows"] = data
        return len(data)

    day_pricing = {
        "monday": {"is_open": False, "member_price": 1000.0, "non_member_price": 10000.0},
        "tuesday": {"is_open": True, "member_price": 1000.0, "non_member_price": 10000.0},
        "wednesday": {"is_open": True, "member_price": 3000.0, "non_member_price": 13000.0},
        "thursday": {"is_open": True, "member_price": 3000.0, "non_member_price": 13000.0},
        "friday": {"is_open": True, "member_price": 1000.0, "non_member_price": 10000.0},
        "saturday": {"is_open": True, "member_price": 3000.0, "non_member_price": 13000.0},
        "sunday": {"is_open": True, "member_price": 1000.0, "non_member_price": 10000.0},
    }

    # 2026-08-03 is a Monday, 2026-08-05 is a Wednesday.
    payload = {
        "start_date": "2026-08-03",
        "end_date": "2026-08-05",
        "start_time": "08:00",
        "end_time": "08:00",
        "time_interval_minutes": 10,
    }

    with patch(
        "src.modules.tee_time.service.settings_service.get_tee_time_day_pricing",
        new_callable=AsyncMock,
        return_value=day_pricing,
    ):
        with patch.object(manager.service.repository, "insert_tee_times_skip_existing", side_effect=_capture_create):
            result = await manager.generate_tee_times(payload)

    # Monday produced nothing; only Tuesday + Wednesday slots exist.
    assert result["count"] == 2
    rows_by_date = {row["tee_date"]: row for row in captured["rows"]}
    assert date(2026, 8, 3) not in rows_by_date
    assert rows_by_date[date(2026, 8, 4)]["member_base_price"] == Decimal("1000.0")
    assert rows_by_date[date(2026, 8, 4)]["non_member_base_price"] == Decimal("10000.0")
    assert rows_by_date[date(2026, 8, 5)]["member_base_price"] == Decimal("3000.0")
    assert rows_by_date[date(2026, 8, 5)]["non_member_base_price"] == Decimal("13000.0")


async def test_book_tee_time_success(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    tee_time_data = {
        "id": "tt1",
        "is_available": True,
        "is_cancelled": False,
        "current_players": 0,
        "max_players": 4,
        "member_base_price": Decimal("1000.00"),
        "non_member_base_price": Decimal("2000.00"),
        "discount_percentage": Decimal("0")
    }
    
    account_data = {"id": sample_account_id, "email": "test@example.com"}
    
    payment_init = {
        "payment_id": "123e4567-e89b-12d3-a456-426614174003",
        "payment_reference": "ref123",
        "authorization_url": "https://paystack.com/checkout",
        "access_code": "abc123",
        "status": "pending"
    }
    
    booking_data = {
        "id": "123e4567-e89b-12d3-a456-426614174001",
        "tee_time_id": "123e4567-e89b-12d3-a456-426614174002",
        "account_id": sample_account_id
    }
    
    payment_type_data = {"id": "123e4567-e89b-12d3-a456-426614174004", "name": "tee_time"}
    
    manager.service.repository.get_data = AsyncMock(side_effect=[
        account_data,
        payment_type_data
    ])
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    manager.service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    manager.service.repository.release_slots = AsyncMock(return_value=True)
    manager.service.repository.check_active_membership = AsyncMock(return_value=False)
    manager.service.repository.count_active_bookings_for_account_on_date = AsyncMock(return_value=0)
    
    with patch.object(manager.service.payment_manager, "initialize_payment", return_value=payment_init):
        with patch.object(manager.service.repository, "update_data", return_value=True):
            with patch.object(manager.service.repository, "create_data", return_value=booking_data):
                with patch.object(manager.service.notification_service, "publish_user_notification", new_callable=AsyncMock):
                     # Patch BaseManager.get_data used by service inside book_tee_time if it's called on repository
                     # Actually we already mocked repository.get_data above.
                    result = await manager.book_tee_time({
                        "tee_time_id": "123e4567-e89b-12d3-a456-426614174002",
                        "account_id": sample_account_id,
                        "players_count": 2
                    })
                    assert result["booking_id"] == "123e4567-e89b-12d3-a456-426614174001"


async def test_book_tee_time_within_daily_limit(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    tee_time_data = {
        "id": "tt1",
        "tee_date": date(2026, 8, 20),
        "is_available": True,
        "is_cancelled": False,
        "current_players": 0,
        "max_players": 4,
        "member_base_price": Decimal("1000.00"),
        "non_member_base_price": Decimal("2000.00"),
        "discount_percentage": Decimal("0")
    }
    account_data = {"id": sample_account_id, "email": "test@example.com"}
    payment_init = {
        "payment_id": "pay-1",
        "payment_reference": "ref1",
        "authorization_url": "https://paystack.com/checkout",
        "access_code": "abc",
        "status": "pending",
    }
    booking_data = {"id": "b1", "tee_time_id": "tt1", "account_id": sample_account_id}
    payment_type_data = {"id": "pt1", "name": "tee_time"}

    manager.service.repository.get_data = AsyncMock(side_effect=[
        account_data,
        payment_type_data
    ])
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    manager.service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    manager.service.repository.release_slots = AsyncMock(return_value=True)
    manager.service.repository.check_active_membership = AsyncMock(return_value=False)
    manager.service.repository.count_active_bookings_for_account_on_date = AsyncMock(return_value=3)

    with patch.object(manager.service.payment_manager, "initialize_payment", return_value=payment_init):
        with patch.object(manager.service.repository, "update_data", return_value=True):
            with patch.object(manager.service.repository, "create_data", return_value=booking_data):
                with patch.object(manager.service.notification_service, "publish_user_notification", new_callable=AsyncMock):
                    result = await manager.book_tee_time({
                        "tee_time_id": "tt1",
                        "account_id": sample_account_id,
                        "players_count": 2,
                    })
                    assert result["booking_id"] == "b1"


async def test_book_tee_time_exceeds_daily_limit(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    tee_time_data = {
        "id": "tt1",
        "tee_date": date(2026, 8, 20),
        "is_available": True,
        "is_cancelled": False,
        "current_players": 0,
        "max_players": 4,
        "member_base_price": Decimal("1000.00"),
        "non_member_base_price": Decimal("2000.00"),
        "discount_percentage": Decimal("0")
    }
    account_data = {"id": sample_account_id, "email": "test@example.com"}

    manager.service.repository.get_data = AsyncMock(side_effect=[account_data])
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    manager.service.repository.count_active_bookings_for_account_on_date = AsyncMock(return_value=4)

    with pytest.raises(HTTPException) as exc_info:
        await manager.book_tee_time({
            "tee_time_id": "tt1",
            "account_id": sample_account_id,
            "players_count": 2,
        })
    assert exc_info.value.status_code == 400
    assert "daily booking limit" in str(exc_info.value.detail)


async def test_book_tee_time_daily_limit_disabled_when_zero(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    tee_time_data = {
        "id": "tt1",
        "tee_date": date(2026, 8, 20),
        "is_available": True,
        "is_cancelled": False,
        "current_players": 0,
        "max_players": 4,
        "member_base_price": Decimal("1000.00"),
        "non_member_base_price": Decimal("2000.00"),
        "discount_percentage": Decimal("0")
    }
    account_data = {"id": sample_account_id, "email": "test@example.com"}
    payment_init = {
        "payment_id": "pay-1",
        "payment_reference": "ref1",
        "authorization_url": "https://paystack.com/checkout",
        "access_code": "abc",
        "status": "pending",
    }
    booking_data = {"id": "b1", "tee_time_id": "tt1", "account_id": sample_account_id}
    payment_type_data = {"id": "pt1", "name": "tee_time"}

    manager.service.repository.get_data = AsyncMock(side_effect=[
        account_data,
        payment_type_data
    ])
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    manager.service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    manager.service.repository.release_slots = AsyncMock(return_value=True)
    manager.service.repository.check_active_membership = AsyncMock(return_value=False)
    manager.service.repository.count_active_bookings_for_account_on_date = AsyncMock(return_value=999)

    with patch(
        "src.modules.tee_time.service.settings_service.get_booking_settings",
        new_callable=AsyncMock,
        return_value={
            "max_players_per_tee_time": 4,
            "max_bookings_per_account_per_day": 0,
        },
    ):
        with patch.object(manager.service.payment_manager, "initialize_payment", return_value=payment_init):
            with patch.object(manager.service.repository, "update_data", return_value=True):
                with patch.object(manager.service.repository, "create_data", return_value=booking_data):
                    with patch.object(manager.service.notification_service, "publish_user_notification", new_callable=AsyncMock):
                        result = await manager.book_tee_time({
                            "tee_time_id": "tt1",
                            "account_id": sample_account_id,
                            "players_count": 2,
                        })
                        assert result["booking_id"] == "b1"


async def test_starter_book_tee_time_exceeds_daily_limit(mock_db):
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    tee_time_data = {
        "id": "tt1",
        "tee_date": date(2026, 8, 20),
        "is_available": True,
        "is_cancelled": False,
        "current_players": 0,
        "max_players": 4,
        "member_base_price": Decimal("1000.00"),
        "non_member_base_price": Decimal("2000.00"),
        "discount_percentage": Decimal("0")
    }

    manager.service.repository.get_data = AsyncMock(return_value={"data": [tee_time_data]})
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    manager.service.repository.count_active_bookings_for_account_on_date = AsyncMock(return_value=4)
    manager.service._resolve_starter_booking_account = AsyncMock(
        return_value={"id": "acc-1", "first_name": "John", "last_name": "Smith"}
    )

    with pytest.raises(HTTPException) as exc_info:
        await manager.starter_book_tee_time(
            "tt1",
            {"account_id": "acc-1", "players_count": 1},
            created_by="starter-1",
        )
    assert exc_info.value.status_code == 400
    assert "daily booking limit" in str(exc_info.value.detail)


async def test_resolve_starter_booking_account_accepts_tybid(mock_db):
    manager = TeeTimeManager(mock_db)
    manager.service.repository.get_data = AsyncMock(
        return_value={
            "data": [
                {
                    "id": "acc-1",
                    "tybid": "JO/001",
                    "first_name": "John",
                    "last_name": "Smith",
                }
            ]
        }
    )

    result = await manager.service._resolve_starter_booking_account(
        {"tybid": "JO/001"}
    )

    assert result["id"] == "acc-1"


async def test_resolve_starter_booking_account_accepts_email(mock_db):
    manager = TeeTimeManager(mock_db)
    manager.service.account_manager.get_account_by_email = AsyncMock(
        return_value={
            "id": "acc-email",
            "email": "guest@example.com",
            "first_name": "Guest",
            "last_name": "Player",
        }
    )

    result = await manager.service._resolve_starter_booking_account(
        {"email": "guest@example.com"}
    )

    assert result["id"] == "acc-email"


async def test_resolve_starter_booking_account_creates_guest_with_email(mock_db):
    manager = TeeTimeManager(mock_db)
    manager.service.account_manager.get_account_by_email = AsyncMock(
        return_value=None
    )
    manager.service.account_manager.get_account_by_phone = AsyncMock(
        return_value=None
    )
    manager.service.account_manager.create_guest_account = AsyncMock(
        return_value={"id": "guest-1"}
    )
    manager.service.account_manager.get_account = AsyncMock(
        return_value={"id": "guest-1", "email": "guest@example.com"}
    )

    result = await manager.service._resolve_starter_booking_account(
        {
            "first_name": "Guest",
            "last_name": "Player",
            "email": "guest@example.com",
        }
    )

    assert result["id"] == "guest-1"
    manager.service.account_manager.create_guest_account.assert_awaited_once()
    payload = manager.service.account_manager.create_guest_account.await_args.args[0]
    assert payload["email"] == "guest@example.com"
    assert payload["send_welcome_email"] is True


async def test_book_tee_time_not_available(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    
    account_data = {"id": sample_account_id, "email": "test@example.com"}
    tee_time_data = {
        "id": "123e4567-e89b-12d3-a456-426614174002",
        "is_available": False,
        "is_cancelled": False
    }
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    manager.service.repository.get_data = AsyncMock(return_value=account_data)
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.book_tee_time({
            "tee_time_id": "tt1",
            "account_id": sample_account_id,
            "players_count": 1
        })
    assert exc_info.value.status_code == 400


async def test_book_tee_time_refuses_a_player_already_in_the_slot(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    service = manager.service
    service.repository.get_data = AsyncMock(return_value={"id": sample_account_id, "email": "b@example.com"})
    service.repository.get_tee_time_for_update = AsyncMock(
        return_value={"id": "tt1", "is_available": True, "is_cancelled": False, "current_players": 1, "max_players": 4}
    )
    service._ensure_tee_time_not_past = Mock(return_value=None)
    service._ensure_course_open = AsyncMock(return_value=None)
    service.repository.find_accounts_already_in_tee_time = AsyncMock(
        return_value=[{"id": "mr-a", "first_name": "Mr", "last_name": "A"}]
    )
    with patch("src.utils.email_gate.require_verified_email", return_value="b@example.com"):
        with pytest.raises(HTTPException) as exc_info:
            await manager.book_tee_time({
                "tee_time_id": "tt1",
                "account_id": sample_account_id,
                "players_count": 2,
                "players": [{"account_id": "mr-a"}],
            })
    assert exc_info.value.status_code == 409
    assert exc_info.value.detail["code"] == "player_already_booked"
    assert exc_info.value.detail["player_names"] == ["Mr A"]


async def test_book_tee_time_cancelled(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    
    account_data = {"id": sample_account_id, "email": "test@example.com"}
    tee_time_data = {
        "id": "123e4567-e89b-12d3-a456-426614174002",
        "is_available": True,
        "is_cancelled": True
    }
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    manager.service.repository.get_data = AsyncMock(return_value=account_data)
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.book_tee_time({
            "tee_time_id": "tt1",
            "account_id": sample_account_id,
            "players_count": 1
        })
    assert exc_info.value.status_code == 400


async def test_book_tee_time_exceeds_capacity(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    
    account_data = {"id": sample_account_id, "email": "test@example.com"}
    tee_time_data = {
        "id": "123e4567-e89b-12d3-a456-426614174002",
        "is_available": True,
        "is_cancelled": False,
        "current_players": 3,
        "max_players": 4,
        "member_base_price": Decimal("1000.00"),
        "non_member_base_price": Decimal("2000.00")
    }
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    manager.service.repository.get_data = AsyncMock(return_value=account_data)
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=tee_time_data)
    manager.service.repository.check_active_membership = AsyncMock(return_value=False)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.book_tee_time({
            "tee_time_id": "tt1",
            "account_id": sample_account_id,
            "players_count": 2  # Would exceed capacity (3 + 2 > 4)
        })
    assert exc_info.value.status_code == 400


def _tx_db(mock_db):
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    return mock_db


async def test_confirm_payment_and_booking_success(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    booking_data = {
        "id": "123e4567-e89b-12d3-a456-426614174001",
        "payment_id": "123e4567-e89b-12d3-a456-426614174003",
        "account_id": "123e4567-e89b-12d3-a456-426614174000",
        "tee_time_id": "123e4567-e89b-12d3-a456-426614174002",
        "booking_status": "pending",
    }
    payment_data = {"id": booking_data["payment_id"], "reference": "ref123", "status": "completed"}
    manager.service.repository.get_data = AsyncMock(side_effect=[
        booking_data, payment_data, {**booking_data, "booking_status": "confirmed"}, {},
    ])
    manager.service.repository.lock_booking_for_update = AsyncMock(return_value=dict(booking_data))
    mock_db.commit = AsyncMock(return_value=None)

    with patch.object(manager.service.payment_manager, "verify_payment", return_value={"status": "completed", "reference": "ref123", "amount": 1000}):
        with patch.object(manager.service.repository, "update_data", return_value=True):
            with patch.object(manager.service.notification_service, "publish_user_notification", new_callable=AsyncMock):
                result = await manager.confirm_payment_and_booking(booking_data["id"])
    assert result["status"] == "success"
    confirm_sql, confirm_params = mock_db.commit.await_args.args
    assert "booking_status = 'confirmed'" in confirm_sql
    assert confirm_params[0] == booking_data["id"]


async def test_confirm_payment_and_booking_not_found(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    manager.service.repository.get_data = AsyncMock(return_value=None)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.confirm_payment_and_booking("123e4567-e89b-12d3-a456-426614174000")
    assert exc_info.value.status_code == 404


async def test_cancel_tee_time_booking_success(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.cancel_booking_if_active = AsyncMock(return_value={
        "id": "b1", "tee_time_id": "tt1", "players_count": 2,
    })
    repo.release_slots = AsyncMock(return_value={"current_players": 0, "max_players": 4, "is_available": True})
    repo.update_data = AsyncMock()
    with patch.object(manager.service.notification_service, "notify_tee_time_update", new_callable=AsyncMock) as bcast:
        result = await manager.cancel_tee_time_booking("b1", "User cancelled")
    assert result is True
    repo.cancel_booking_if_active.assert_awaited_once_with("b1", "User cancelled", only_if_pending=False)
    repo.release_slots.assert_awaited_once_with("tt1", 2)
    # Seat counters are never written from a stale read.
    repo.update_data.assert_not_awaited()
    assert bcast.await_args.kwargs["current_players"] == 0


async def test_cancel_tee_time_booking_already_cancelled(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.cancel_booking_if_active = AsyncMock(return_value=None)  # lost the race / already cancelled
    repo.get_data = AsyncMock(return_value={"id": "b1", "booking_status": "cancelled"})
    repo.release_slots = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await manager.cancel_tee_time_booking("b1")
    assert exc_info.value.status_code == 400
    repo.release_slots.assert_not_awaited()


async def test_cancel_booking_sql_is_conditional():
    from src.modules.tee_time.repository import TeeTimeRepository
    db = AsyncMock()
    db.select = AsyncMock(return_value=[])
    repo = TeeTimeRepository(db)
    assert await repo.cancel_booking_if_active("b1", "x") is None
    sql = db.select.await_args.args[0]
    assert "booking_status <> 'cancelled'" in sql and "RETURNING" in sql
    await repo.cancel_booking_if_active("b1", "x", only_if_pending=True)
    assert "booking_status = 'pending'" in db.select.await_args.args[0]


async def test_release_slots_does_not_force_available():
    from src.modules.tee_time.repository import TeeTimeRepository
    db = AsyncMock()
    db.select = AsyncMock(return_value=[{"id": "tt1", "current_players": 1, "max_players": 4, "is_available": False}])
    repo = TeeTimeRepository(db)
    result = await repo.release_slots("tt1", 1)
    sql = db.select.await_args.args[0]
    assert "current_players - $2" in sql
    assert "is_available = true," not in sql
    assert "ELSE is_available" in sql
    assert result["is_available"] is False


async def test_cleanup_expired_bookings(mock_db):
    manager = TeeTimeManager(mock_db)
    expired_bookings = [
        {
            "id": "123e4567-e89b-12d3-a456-426614174001",
            "payment_expires_at": (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        }
    ]
    
    manager.service.repository.get_expired_pending_bookings = AsyncMock(return_value=expired_bookings)
    
    with patch.object(manager.service, "cancel_tee_time_booking", new_callable=AsyncMock, return_value=True):
        result = await manager.cleanup_expired_bookings()
        assert result["cleaned"] >= 0


async def test_update_tee_time_success(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    current_data = {
        "id": "tt1",
        "tee_date": date.today(),
        "tee_time": time(10, 0),
        "name": "Tee Time 10:00",
        "category": "regular",
        "current_players": 2,
        "max_players": 4,
        "is_available": True,
        "is_system_generated": True,
        "is_manual_override": False,
    }
    repo = manager.service.repository
    repo.lock_tee_time = AsyncMock(return_value=dict(current_data))
    repo.find_tee_time_at = AsyncMock(return_value=None)
    repo.get_active_booking_accounts_for_tee_time = AsyncMock(return_value=[])

    with patch.object(repo, "update_data", return_value={"id": "tt1"}) as mock_update:
        result = await manager.update_tee_time(
            "tt1",
            {"tee_time": "11:00", "name": "Kitty 3:00", "category": "KITTY", "current_players": 0},
        )
        assert result is not None
        sent_payload = mock_update.await_args.args[2]
        assert sent_payload["name"] == "Kitty 3:00"
        assert sent_payload["category"] == "kitty"
        assert sent_payload["is_manual_override"] is True
        assert "current_players" not in sent_payload
        assert "is_available" not in sent_payload


async def test_update_tee_time_collision_returns_409_and_deletes_nothing(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2030, 1, 5), "tee_time": time(10, 0),
        "current_players": 0, "max_players": 4,
    })
    repo.find_tee_time_at = AsyncMock(return_value={"id": "other"})
    repo.update_data = AsyncMock()
    mock_db.commit = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await manager.update_tee_time("tt1", {"tee_time": "10:10"})
    assert exc_info.value.status_code == 409
    repo.update_data.assert_not_awaited()
    for call in mock_db.commit.await_args_list:
        assert "DELETE" not in call.args[0].upper()


async def test_update_tee_time_rejects_max_below_booked(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2030, 1, 5), "tee_time": time(10, 0),
        "current_players": 3, "max_players": 4,
    })
    repo.update_data = AsyncMock()
    with pytest.raises(HTTPException) as exc_info:
        await manager.update_tee_time("tt1", {"max_players": 2})
    assert exc_info.value.status_code == 400
    repo.update_data.assert_not_awaited()


async def test_update_tee_time_move_notifies_booked_players(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2030, 1, 5), "tee_time": time(10, 0),
        "current_players": 2, "max_players": 4, "is_available": True,
    })
    repo.find_tee_time_at = AsyncMock(return_value=None)
    repo.update_data = AsyncMock(return_value={"id": "tt1"})
    repo.get_active_booking_accounts_for_tee_time = AsyncMock(
        return_value=[{"booking_id": "b1", "account_id": "a1"}, {"booking_id": "b2", "account_id": "a2"}]
    )
    with patch.object(manager.service.notification_service, "publish_user_notification", new_callable=AsyncMock) as pub:
        await manager.update_tee_time("tt1", {"tee_time": "11:30"})
    assert pub.await_count == 2
    assert {c.kwargs["user_id"] for c in pub.await_args_list} == {"a1", "a2"}
    assert all(c.kwargs["notification_type"] == "tee_time_rescheduled" for c in pub.await_args_list)


async def test_delete_tee_time_success(mock_db):
    manager = TeeTimeManager(mock_db)
    manager.service.repository.get_data = AsyncMock(
        return_value={"id": "tt1", "current_players": 0}
    )
    manager.service.repository.count_bookings_for_tee_time = AsyncMock(
        return_value=0
    )
    manager.service.repository.delete_data = AsyncMock(return_value=True)

    result = await manager.delete_tee_time("tt1")
    assert result == {"id": "tt1", "status": "deleted"}


async def test_get_active_tee_time_bookings_success(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    active_booking = {
        "id": "tt1",
        "tee_date": date.today(),
        "tee_time": time(10, 0),
        "duration_minutes": 60
    }
    
    manager.db.select = AsyncMock(return_value=[active_booking])
    
    result = await manager.get_active_tee_time_bookings(sample_account_id)
    assert result is not None


async def test_get_next_tee_time_booking_success(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    next_booking = {
        "id": "tt1",
        "tee_date": date.today() + timedelta(days=1),
        "tee_time": time(10, 0)
    }
    
    manager.db.select = AsyncMock(return_value=[next_booking])
    
    result = await manager.get_next_tee_time_booking(sample_account_id)
    assert result is not None


# Router tests
async def test_get_tee_times_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import get_tee_times
    
    mock_request.query_params = {}
    mock_request.state.current_user = None
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={
            "data": [{"id": "tt1", "tee_date": date.today(), "tee_time": time(10, 0)}],
            "meta": {"total": 1}
        })
        mock_manager_instance._is_member = AsyncMock(return_value=False)
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_tee_times(mock_request, mock_db)
        assert result is not None


async def test_schedule_limits_results_to_the_day_and_includes_cancelled_slots(mock_db, mock_request):
    from src.modules.tee_time.router import WEEKDAY_SETTINGS_KEYS, get_tee_sheet

    day = date(2026, 10, 10)
    mock_request.state.current_user = {"sub": "staff-1", "permissions": {"tee_times": "view"}}
    row = {
        "id": "tt1", "tee_date": day, "tee_time": time(10),
        "duration_minutes": 15, "max_players": 4, "current_players": 0,
        "member_base_price": 0, "non_member_base_price": 2000, "is_cancelled": True,
    }
    with patch("src.modules.tee_time.router.TeeTimeManager") as manager, patch(
        "src.modules.tee_time.router.settings_service.get_tee_time_day_pricing",
        new=AsyncMock(return_value={key: {"is_open": True} for key in WEEKDAY_SETTINGS_KEYS}),
    ):
        manager.return_value.release_lapsed_holds_soon = AsyncMock()
        manager.return_value.get_data = AsyncMock(return_value={"data": [row], "meta": {"total": 1}})
        response = await get_tee_sheet(mock_request, day, status="closed", q="", page=1, page_size=50, db=mock_db)

    filters = manager.return_value.get_data.await_args.kwargs["filters"]
    assert filters["start_date"] == filters["end_date"] == day.isoformat()
    assert filters["_schedule_status"] == "closed"
    body = json.loads(response.body)
    assert body["data"][0]["is_cancelled"] is True
    assert body["data"][0]["member_base_price"] == 0


async def test_schedule_create_uses_manage_permission_and_does_not_replace_a_slot(mock_db, mock_request):
    from src.modules.tee_time.router import ScheduleTeeTimeInput, create_schedule_slot

    input_data = ScheduleTeeTimeInput.model_validate({
        "teeDate": "2026-10-10", "teeTime": "14:00",
        "memberBasePrice": 0, "nonMemberBasePrice": 2000,
    })
    mock_request.state.current_user = {"sub": "staff-1", "permissions": {"tee_times": "view"}}
    with pytest.raises(HTTPException) as denied:
        await create_schedule_slot(mock_request, input_data, db=mock_db)
    assert denied.value.status_code == 403

    mock_request.state.current_user["permissions"]["tee_times"] = "manage"
    with patch("src.modules.tee_time.router.TeeTimeManager") as manager:
        manager.return_value.service._derive_time_slot.return_value = "afternoon"
        manager.return_value.create_data = AsyncMock(return_value=None)
        with pytest.raises(HTTPException) as duplicate:
            await create_schedule_slot(mock_request, input_data, db=mock_db)
    assert duplicate.value.status_code == 409
    table, values = manager.return_value.create_data.await_args.args
    assert table == "tee_times" and values["time_slot"] == "afternoon"
    assert "current_players" not in values
    assert manager.return_value.create_data.await_args.kwargs["on_conflict"] is True


async def test_generate_tee_times_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import generate_tee_times
    
    mock_request.json = AsyncMock(return_value={
        "start_date": "2024-01-01",
        "start_time": "08:00",
        "end_date": "2024-01-01",
        "end_time": "10:00",
        "time_interval_minutes": 30
    })
    mock_request.state.current_user = {"account_type": "admin", "sub": "u1"}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.generate_tee_times = AsyncMock(return_value={"count": 4})
        mock_mgr.return_value = mock_manager_instance
        
        result = await generate_tee_times(mock_request, mock_db)
        assert result is not None


async def test_book_tee_time_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tee_time.router import book_tee_time
    
    mock_request.json = AsyncMock(return_value={"players_count": 2})
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.book_tee_time = AsyncMock(return_value={
            "booking_id": "b1",
            "payment_id": "p1",
            "authorization_url": "https://paystack.com/checkout"
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await book_tee_time("tt1", mock_request, mock_db)
        assert result is not None


async def test_get_user_bookings_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tee_time.router import get_user_bookings
    
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_account_bookings = AsyncMock(return_value={
            "data": [{"id": "b1", "tee_date": date.today()}],
            "meta": {"total": 1}
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_user_bookings(mock_request, mock_db)
        assert result is not None
        called_filters = mock_manager_instance.get_account_bookings.await_args.args[0]
        assert called_filters["booking_time_filter"] == "upcoming"


async def test_get_user_bookings_endpoint_respects_date_filter(mock_db, mock_request, sample_account_id):
    from src.modules.tee_time.router import get_user_bookings

    mock_request.query_params = {"booking_time_filter": "past"}
    mock_request.state.current_user = {"sub": sample_account_id}

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_account_bookings = AsyncMock(return_value={
            "data": [],
            "meta": {"total": 0}
        })
        mock_mgr.return_value = mock_manager_instance

        result = await get_user_bookings(mock_request, mock_db)
        assert result is not None
        called_filters = mock_manager_instance.get_account_bookings.await_args.args[0]
        assert called_filters["booking_time_filter"] == "past"


async def test_delete_tee_time_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import delete_tee_time

    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.delete_tee_time = AsyncMock(
            return_value={"id": "tt1", "status": "deleted"}
        )
        mock_mgr.return_value = mock_manager_instance

        result = await delete_tee_time("tt1", mock_request, mock_db)
        assert result is not None


async def test_get_active_tee_time_bookings_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tee_time.router import get_active_tee_time_bookings
    
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_next_tee_time_booking = AsyncMock(return_value={
            "id": "tt1",
            "tee_date": date.today().isoformat(),
            "tee_time": time(10, 0).isoformat(),
            "duration_minutes": 60
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_active_tee_time_bookings(mock_request, mock_db)
        assert result is not None


async def test_get_booking_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tee_time.router import get_booking
    
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={
            "id": "b1",
            "account_id": sample_account_id,
            "tee_time_id": "tt1"
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_booking("b1", mock_request, mock_db)
        assert result is not None


async def test_cancel_booking_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import cancel_booking

    owner = mock_request.state.current_user["sub"]
    mock_request.json = AsyncMock(return_value={"cancellation_reason": "User cancelled"})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={"id": "b1", "account_id": owner})
        mock_manager_instance.cancel_booking_with_policy = AsyncMock(
            return_value={"booking_id": "b1", "status": "cancelled", "refunded": True, "refund_amount": 5000.0}
        )
        mock_mgr.return_value = mock_manager_instance

        result = await cancel_booking("b1", mock_request, mock_db)
        assert result is not None
        kwargs = mock_manager_instance.cancel_booking_with_policy.await_args.kwargs
        assert kwargs["is_staff"] is False
        assert kwargs["accept_no_refund"] is False


async def test_confirm_payment_and_booking_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import confirm_payment_and_booking
    
    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(return_value={
            "status": "success",
            "booking": {"id": "b1"},
            "payment": {"id": "p1"}
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await confirm_payment_and_booking("b1", mock_request, mock_db)
        assert result is not None


async def test_starter_book_tee_time_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import starter_book_tee_time

    mock_request.state.current_user = {"sub": "admin1", "account_type": "starter"}
    mock_request.json = AsyncMock(
        return_value={
            "account_id": "acc1",
            "players_count": 1,
            "amount": 240,
            "method": "cash",
        }
    )

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.starter_book_tee_time = AsyncMock(
            return_value={"booking": {"id": "b1"}, "payment": {"paymentId": "p1"}}
        )
        mock_mgr.return_value = mock_manager_instance

        result = await starter_book_tee_time("tee1", mock_request, mock_db)
        assert result is not None


async def test_get_starter_bookings_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import get_starter_bookings

    mock_request.state.current_user = {"sub": "admin1", "account_type": "starter"}

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_starter_bookings = AsyncMock(
            return_value=[{"id": "b1", "isManualPayment": True}]
        )
        mock_mgr.return_value = mock_manager_instance

        result = await get_starter_bookings(mock_request, db=mock_db)
        assert result is not None


async def test_starter_check_in_booking_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import starter_check_in_booking

    mock_request.state.current_user = {"sub": "admin1", "account_type": "starter"}
    mock_request.json = AsyncMock(return_value={"notes": "arrived"})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.starter_check_in_booking = AsyncMock(
            return_value={"id": "b1", "isStarterCheckedIn": True}
        )
        mock_mgr.return_value = mock_manager_instance

        result = await starter_check_in_booking("b1", mock_request, mock_db)
        assert result is not None


async def test_confirm_payment_and_booking_endpoint_empty_body_uses_defaults(
    mock_db, mock_request
):
    from src.modules.tee_time.router import confirm_payment_and_booking

    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}
    mock_request.body = AsyncMock(return_value=b"")
    mock_request.json = AsyncMock(
        side_effect=json.JSONDecodeError("Expecting value", "", 0)
    )

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(
            return_value={
                "status": "success",
                "booking": {"id": "b1"},
                "payment": {"id": "p1"},
            }
        )
        mock_mgr.return_value = mock_manager_instance

        result = await confirm_payment_and_booking("b1", mock_request, mock_db)
        assert result is not None
        mock_manager_instance.confirm_payment_and_booking.assert_awaited_once_with(
            booking_id="b1",
            provider="paystack",
            receipt_data=None,
            expected_bundle_id=None,
            expected_product_id=None,
        )


async def test_confirm_payment_and_booking_endpoint_invalid_json_uses_defaults(
    mock_db, mock_request
):
    from src.modules.tee_time.router import confirm_payment_and_booking

    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}
    mock_request.json = AsyncMock(
        side_effect=json.JSONDecodeError("Expecting value", "{not-json", 1)
    )

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(
            return_value={
                "status": "success",
                "booking": {"id": "b1"},
                "payment": {"id": "p1"},
            }
        )
        mock_mgr.return_value = mock_manager_instance

        result = await confirm_payment_and_booking("b1", mock_request, mock_db)
        assert result is not None
        mock_manager_instance.confirm_payment_and_booking.assert_awaited_once_with(
            booking_id="b1",
            provider="paystack",
            receipt_data=None,
            expected_bundle_id=None,
            expected_product_id=None,
        )


async def test_confirm_payment_and_booking_rejects_matching_reference_without_user(
    mock_db, mock_request
):
    from src.modules.tee_time.router import confirm_payment_and_booking

    mock_request.state.current_user = {}
    mock_request.query_params = {}
    mock_request.json = AsyncMock(return_value={"paymentReference": "PAY_OK"})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(
            side_effect=[
                {"data": [{"id": "b1", "account_id": "acc1", "payment_id": "p1"}]},
                {"data": [{"id": "p1", "reference": "PAY_OK"}]},
            ]
        )
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(
            return_value={
                "status": "success",
                "booking": {"id": "b1"},
                "payment": {"id": "p1"},
            }
        )
        mock_mgr.return_value = mock_manager_instance

        with pytest.raises(Exception) as exc_info:
            await confirm_payment_and_booking("b1", mock_request, mock_db)

        assert getattr(exc_info.value, "status_code", None) == 403
        mock_manager_instance.confirm_payment_and_booking.assert_not_awaited()

async def test_confirm_payment_and_booking_rejects_direct_booking_id_without_user(
    mock_db, mock_request
):
    from src.modules.tee_time.router import confirm_payment_and_booking

    mock_request.state.current_user = {}
    mock_request.query_params = {}
    mock_request.json = AsyncMock(return_value={})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(
            return_value={
                "data": [{"id": "b1", "account_id": "acc1", "payment_id": "p1"}]
            }
        )
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(
            return_value={
                "status": "success",
                "booking": {"id": "b1"},
                "payment": {"id": "p1"},
            }
        )
        mock_mgr.return_value = mock_manager_instance

        with pytest.raises(Exception) as exc_info:
            await confirm_payment_and_booking("b1", mock_request, mock_db)

        assert getattr(exc_info.value, "status_code", None) == 403
        mock_manager_instance.confirm_payment_and_booking.assert_not_awaited()

async def test_confirm_payment_and_booking_accepts_payment_id_path(
    mock_db, mock_request
):
    from src.modules.tee_time.router import confirm_payment_and_booking

    mock_request.state.current_user = {"sub": "acc1"}  # the booking owner
    mock_request.query_params = {}
    mock_request.json = AsyncMock(return_value={})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(
            side_effect=[
                {"data": []},
                {"data": [{"id": "p1", "reference": "PAY_OK"}]},
                {"data": [{"id": "b1", "account_id": "acc1", "payment_id": "p1"}]},
            ]
        )
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(
            return_value={
                "status": "success",
                "booking": {"id": "b1"},
                "payment": {"id": "p1"},
            }
        )
        mock_mgr.return_value = mock_manager_instance

        result = await confirm_payment_and_booking("p1", mock_request, mock_db)

        assert result is not None
        mock_manager_instance.confirm_payment_and_booking.assert_awaited_once_with(
            booking_id="b1",
            provider="paystack",
            receipt_data=None,
            expected_bundle_id=None,
            expected_product_id=None,
        )


async def test_confirm_payment_and_booking_accepts_payment_reference_path(
    mock_db, mock_request
):
    from src.modules.tee_time.router import confirm_payment_and_booking

    mock_request.state.current_user = {"sub": "acc1"}  # the booking owner
    mock_request.query_params = {}
    mock_request.json = AsyncMock(return_value={})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(
            side_effect=[
                {"data": []},
                {"data": []},
                {"data": [{"id": "p1", "reference": "PAY_OK"}]},
                {"data": [{"id": "b1", "account_id": "acc1", "payment_id": "p1"}]},
            ]
        )
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(
            return_value={
                "status": "success",
                "booking": {"id": "b1"},
                "payment": {"id": "p1"},
            }
        )
        mock_mgr.return_value = mock_manager_instance

        result = await confirm_payment_and_booking("PAY_OK", mock_request, mock_db)

        assert result is not None
        mock_manager_instance.confirm_payment_and_booking.assert_awaited_once_with(
            booking_id="b1",
            provider="paystack",
            receipt_data=None,
            expected_bundle_id=None,
            expected_product_id=None,
        )


async def test_confirm_payment_and_booking_ignores_mismatched_reference_for_direct_booking_id(
    mock_db, mock_request
):
    from src.modules.tee_time.router import confirm_payment_and_booking

    mock_request.state.current_user = {"sub": "acc1"}  # the booking owner
    mock_request.query_params = {}
    mock_request.json = AsyncMock(return_value={"paymentReference": "PAY_BAD"})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(
            side_effect=[
                {"data": [{"id": "b1", "account_id": "acc1", "payment_id": "p1"}]},
                {"data": [{"id": "p1", "reference": "PAY_OK"}]},
            ]
        )
        mock_manager_instance.confirm_payment_and_booking = AsyncMock(
            return_value={
                "status": "success",
                "booking": {"id": "b1"},
                "payment": {"id": "p1"},
            }
        )
        mock_mgr.return_value = mock_manager_instance

        result = await confirm_payment_and_booking("b1", mock_request, mock_db)

        assert result is not None
        mock_manager_instance.confirm_payment_and_booking.assert_awaited_once()


async def test_cleanup_expired_bookings_endpoint_smoke(mock_db):
    from src.modules.tee_time.router import cleanup_expired_bookings
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.cleanup_expired_bookings = AsyncMock(return_value={"cleaned": 2})
        mock_mgr.return_value = mock_manager_instance
        
        result = await cleanup_expired_bookings(mock_db)
        assert result is not None


async def test_update_tee_time_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import update_tee_time
    
    mock_request.json = AsyncMock(return_value={"tee_time": "11:00"})
    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.update_tee_time = AsyncMock(return_value={"id": "tt1", "tee_time": time(11, 0)})
        mock_mgr.return_value = mock_manager_instance
        
        result = await update_tee_time("tt1", mock_request, mock_db)
        assert result is not None


async def test_get_booking_qr_code_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tee_time.router import get_booking_qr_code
    mock_request.state.current_user = {"sub": sample_account_id, "account_type": "golfer"}
    
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.get_data = AsyncMock(return_value={"data": [{"id": "booking-123", "account_id": sample_account_id, "qr_code": "data:image/png;base64,..."}]})
        mock_instance.get_booking_qr_code = AsyncMock(return_value={"qr_code": "data:image/png;base64,..."})
        
        result = await get_booking_qr_code("booking-123", mock_request, mock_db)
        assert result is not None


async def test_get_booking_settings_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tee_time.router import get_booking_settings

    mock_request.state.current_user = {"sub": sample_account_id}

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_booking_settings = AsyncMock(
            return_value={
                "booking_window_days": 30,
                "max_players_per_tee_time": 4,
                "max_bookings_per_account_per_day": 4,
            }
        )
        mock_mgr.return_value = mock_manager_instance

        result = await get_booking_settings(mock_request, mock_db)
        assert result is not None


async def test_update_booking_settings_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_time.router import update_booking_settings

    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"max_bookings_per_account_per_day": 2})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.set_booking_settings = AsyncMock(
            return_value={"max_bookings_per_account_per_day": 2}
        )
        mock_mgr.return_value = mock_manager_instance

        result = await update_booking_settings(mock_request, mock_db)
        assert result is not None
        sent_updates = mock_manager_instance.set_booking_settings.await_args.args[0]
        assert sent_updates == {"max_bookings_per_account_per_day": 2}


async def test_update_booking_settings_endpoint_invalid_limit(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.tee_time.router import update_booking_settings

    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"max_bookings_per_account_per_day": -1})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_mgr.return_value = mock_manager_instance

        with pytest.raises(HTTPException) as exc_info:
            await update_booking_settings(mock_request, mock_db)
        assert exc_info.value.status_code == 400
        mock_manager_instance.set_booking_settings.assert_not_awaited()


async def test_update_booking_settings_endpoint_requires_admin(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.tee_time.router import update_booking_settings

    mock_request.state.current_user = {"sub": "golfer1", "account_type": "golfer"}
    mock_request.json = AsyncMock(return_value={"max_bookings_per_account_per_day": 2})

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_mgr.return_value = mock_manager_instance

        with pytest.raises(HTTPException) as exc_info:
            await update_booking_settings(mock_request, mock_db)
        assert exc_info.value.status_code == 403
        mock_manager_instance.set_booking_settings.assert_not_awaited()


# Closed weekdays (admin tee-time settings): never listed or bookable

CLOSED_MONDAY = {
    day: {
        "is_open": day != "monday",
        "member_price": 1000.0,
        "non_member_price": 10000.0,
        "closed_reason": "Course maintenance",
    }
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
}


async def test_book_tee_time_rejects_closed_day(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )
    manager.service.repository.get_data = AsyncMock(return_value={"email": "a@b.c"})
    # 2026-10-12 is a Monday -- a tee time generated before Monday was closed.
    manager.service.repository.get_tee_time_for_update = AsyncMock(
        return_value={
            "id": "tt1",
            "tee_date": date(2026, 10, 12),
            "is_available": True,
            "is_cancelled": False,
            "current_players": 0,
            "max_players": 4,
        }
    )
    manager.service.repository.atomic_reserve_slots = AsyncMock()

    with patch(
        "src.services.settings_service.settings_service.get_tee_time_day_pricing",
        new_callable=AsyncMock,
        return_value=CLOSED_MONDAY,
    ):
        with pytest.raises(HTTPException) as exc:
            await manager.service.book_tee_time(
                {"tee_time_id": "tt1", "account_id": sample_account_id, "players_count": 1}
            )

    assert exc.value.status_code == 400
    assert "closed on Mondays (Course maintenance)" in str(exc.value.detail)
    manager.service.repository.atomic_reserve_slots.assert_not_called()


async def test_generate_with_explicit_pricing_still_skips_closed_day(mock_db):
    manager = TeeTimeManager(mock_db)
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )
    captured = {}

    async def _capture_create(data):
        captured["rows"] = data
        return len(data)

    payload = {
        "start_date": "2026-08-03",  # Monday
        "end_date": "2026-08-04",
        "start_time": "08:00",
        "end_time": "08:00",
        "time_interval_minutes": 10,
        "member_base_price": 5000,
        "non_member_base_price": 15000,
    }
    with patch(
        "src.modules.tee_time.service.settings_service.get_tee_time_day_pricing",
        new_callable=AsyncMock,
        return_value=CLOSED_MONDAY,
    ):
        with patch.object(manager.service.repository, "insert_tee_times_skip_existing", side_effect=_capture_create):
            result = await manager.generate_tee_times(payload)

    assert result["count"] == 1
    (row,) = captured["rows"]
    assert row["tee_date"] == date(2026, 8, 4)
    assert row["member_base_price"] == Decimal("5000")


async def test_closed_day_tee_times_hidden_from_golfers_not_staff(mock_db, mock_request):
    """Closed weekdays are excluded in SQL (so pages/totals are right) for
    golfers only."""
    from src.modules.tee_time.router import get_tee_times

    mock_request.query_params = {"start_date": "2026-10-12"}

    async def filters_for(account_type):
        mock_request.state.current_user = {"sub": "u1", "account_type": account_type}
        with patch("src.modules.tee_time.router.TeeTimeManager") as mgr, patch(
            "src.modules.tee_time.router.settings_service.get_tee_time_day_pricing",
            new_callable=AsyncMock,
            return_value=CLOSED_MONDAY,
        ):
            mgr.return_value.get_data = AsyncMock(return_value={"data": [], "meta": {}})
            mgr.return_value.is_member = AsyncMock(return_value=False)
            mgr.return_value.release_lapsed_holds_soon = AsyncMock(return_value=None)
            await get_tee_times(mock_request, mock_db)
            return mgr.return_value.get_data.await_args.kwargs["filters"]

    assert (await filters_for("golfer"))["_exclude_dows"] == [1]  # Monday
    assert "_exclude_dows" not in await filters_for("admin")


async def test_filtered_tee_times_excludes_closed_dows_in_sql(mock_db):
    from src.modules.tee_time.repository import TeeTimeRepository

    repo = TeeTimeRepository(mock_db)
    mock_db.select = AsyncMock(side_effect=[[{"total": 3}], []])
    result = await repo.get_filtered_tee_times(
        {"start_date": "2026-10-12", "_exclude_dows": [1]}, 1, 10
    )
    count_sql, count_params = mock_db.select.await_args_list[0].args
    data_sql, data_params = mock_db.select.await_args_list[1].args
    assert "EXTRACT(DOW FROM tee_date)" in count_sql
    assert "EXTRACT(DOW FROM tee_date)" in data_sql
    assert [1] in count_params
    assert result["total"] == 3


async def test_weekly_schedule_reports_closed_days(mock_request):
    from src.modules.tee_time.router import get_weekly_schedule

    with patch(
        "src.modules.tee_time.router.settings_service.get_tee_time_day_pricing",
        new_callable=AsyncMock,
        return_value=CLOSED_MONDAY,
    ):
        response = await get_weekly_schedule(mock_request)
    data = json.loads(response.body)["data"]
    assert data["monday"] == {"is_open": False, "closed_reason": "Course maintenance"}
    assert data["tuesday"] == {"is_open": True, "closed_reason": None}


# ---------------------------------------------------------------------------
# Audit fixes: booking confirmation, seats, time zone, generation, cleanup
# ---------------------------------------------------------------------------

def _svc(mock_db):
    from src.modules.tee_time.service import TeeTimeService

    _tx_db(mock_db)
    mock_db.commit = AsyncMock(return_value=None)
    service = TeeTimeService(mock_db)
    service.payment_manager.flag_payment_for_refund = AsyncMock()
    service.payment_manager.refund_payment_to_wallet = AsyncMock(side_effect=RuntimeError("not mocked"))
    service.notification_service.publish_user_notification = AsyncMock()
    service.notification_service.notify_tee_time_update = AsyncMock()
    return service


async def test_finalize_paid_booking_pending_to_confirmed_under_lock(mock_db):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(
        return_value={"id": "b1", "payment_id": "p1", "booking_status": "pending", "tee_time_id": "tt1", "players_count": 2}
    )
    result = await service.finalize_paid_booking("b1", payment_id="p1", qr_code="QR")
    assert result["outcome"] == "confirmed"
    service.repository.lock_booking_for_update.assert_awaited_once_with("b1")
    sql, params = mock_db.commit.await_args.args
    assert "booking_status = 'confirmed'" in sql
    assert params == ("b1", "QR", False)
    service.payment_manager.flag_payment_for_refund.assert_not_awaited()


async def test_finalize_paid_booking_already_confirmed_is_noop(mock_db):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(
        return_value={"id": "b1", "payment_id": "p1", "booking_status": "success", "qr_code": "OLD"}
    )
    service.repository.update_data = AsyncMock()
    result = await service.finalize_paid_booking("b1", payment_id="p1", qr_code="NEW")
    assert result["outcome"] == "already_confirmed"
    mock_db.commit.assert_not_awaited()
    service.repository.update_data.assert_not_awaited()


async def test_finalize_paid_booking_rejects_other_payment(mock_db):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(
        return_value={"id": "b1", "payment_id": "p-real", "booking_status": "pending"}
    )
    result = await service.finalize_paid_booking("b1", payment_id="p-other")
    assert result["outcome"] == "payment_mismatch"
    mock_db.commit.assert_not_awaited()


async def test_finalize_paid_booking_cancelled_reinstated_when_seats_free(mock_db):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(
        return_value={"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "cancellation_source": "payment_expiry", "cancelled_from_status": "pending", "tee_time_id": "tt1", "players_count": 2}
    )
    service.repository.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2099, 1, 1), "tee_time": time(9, 0),
        "current_players": 1, "max_players": 4, "is_cancelled": False,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    mock_db.select = AsyncMock(return_value=[{"current_players": 3, "max_players": 4, "is_available": True}])

    result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "reinstated"
    service.repository.atomic_reserve_slots.assert_awaited_once_with(
        tee_time_id="tt1", players_count=2, expected_current_players=1
    )
    sql, params = mock_db.commit.await_args.args
    assert params[2] is True  # cancellation fields cleared
    service.payment_manager.flag_payment_for_refund.assert_not_awaited()


async def test_finalize_paid_booking_cancelled_without_seats_refunds_to_wallet(mock_db):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(
        return_value={"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "cancellation_source": "payment_expiry", "cancelled_from_status": "pending", "tee_time_id": "tt1",
                      "players_count": 2, "account_id": "a1"}
    )
    service.repository.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2099, 1, 1), "tee_time": time(9, 0),
        "current_players": 4, "max_players": 4, "is_cancelled": False,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=False)
    service.repository.mark_booking_cancel_audit = AsyncMock()
    service.payment_manager.refund_payment_to_wallet = AsyncMock(
        return_value={"payment_id": "p1", "refund_amount": 20000.0, "status": "refunded"}
    )
    service.payment_manager._notify_staff = AsyncMock()

    result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "refunded_to_wallet"
    mock_db.commit.assert_not_awaited()  # booking stays cancelled
    refund = service.payment_manager.refund_payment_to_wallet
    refund.assert_awaited_once()
    assert refund.await_args.args[:2] == ("p1", "a1")
    assert refund.await_args.kwargs["context"]["booking_id"] == "b1"
    service.payment_manager.flag_payment_for_refund.assert_not_awaited()
    # golfer and staff both told
    golfer_msg = service.notification_service.publish_user_notification.await_args.kwargs
    assert golfer_msg["user_id"] == "a1" and "wallet" in golfer_msg["message"]
    service.payment_manager._notify_staff.assert_awaited_once()


async def test_finalize_paid_booking_falls_back_to_flag_when_wallet_refund_fails(mock_db):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(
        return_value={"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "cancellation_source": "payment_expiry", "cancelled_from_status": "pending", "tee_time_id": "tt1",
                      "players_count": 2, "account_id": "a1"}
    )
    service.repository.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2099, 1, 1), "tee_time": time(9, 0),
        "current_players": 4, "max_players": 4, "is_cancelled": False,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=False)
    service.payment_manager.refund_payment_to_wallet = AsyncMock(side_effect=RuntimeError("db down"))

    result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "refund_pending"
    flag = service.payment_manager.flag_payment_for_refund
    flag.assert_awaited_once()
    assert flag.await_args.args[0] == "p1"
    assert flag.await_args.kwargs["context"]["booking_id"] == "b1"


async def test_finalize_paid_booking_past_tee_time_not_reinstated(mock_db):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(
        return_value={"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "cancellation_source": "payment_expiry", "cancelled_from_status": "pending", "tee_time_id": "tt1", "players_count": 1}
    )
    service.repository.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2000, 1, 1), "tee_time": time(9, 0),
        "current_players": 0, "max_players": 4, "is_cancelled": False,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "refund_pending"
    service.repository.atomic_reserve_slots.assert_not_awaited()


async def test_confirm_payment_and_booking_reports_refund_pending(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    booking = {"id": "b1", "payment_id": "p1", "account_id": "a1", "tee_time_id": "tt1", "booking_status": "cancelled"}
    manager.service.repository.get_data = AsyncMock(side_effect=[booking, {"id": "p1", "reference": "r1", "status": "completed"}])
    manager.service.finalize_paid_booking = AsyncMock(return_value={"outcome": "refund_pending", "booking": booking})
    with patch.object(manager.service.payment_manager, "verify_payment", return_value={"status": "success", "reference": "r1", "amount": 1}):
        result = await manager.confirm_payment_and_booking("b1")
    assert result["status"] == "refund_pending"


async def test_book_tee_time_rejects_past_tee_time(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.get_data = AsyncMock(return_value={"id": sample_account_id, "email": "x@example.com"})
    repo.get_tee_time_for_update = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2026, 10, 10), "tee_time": time(7, 0),
        "is_available": True, "is_cancelled": False, "current_players": 0, "max_players": 4,
    })
    repo.atomic_reserve_slots = AsyncMock(return_value=True)
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 10, 7, 30)):
        with pytest.raises(HTTPException) as exc_info:
            await manager.book_tee_time({"tee_time_id": "tt1", "account_id": sample_account_id, "players_count": 1})
    assert exc_info.value.status_code == 400
    repo.atomic_reserve_slots.assert_not_awaited()


async def test_starter_book_rejects_past_tee_time(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(_tx_db(mock_db))
    service = manager.service
    service._resolve_starter_booking_account = AsyncMock(return_value={"id": "a1"})
    service.repository.get_data = AsyncMock(return_value={"id": "tt1"})
    service.repository.get_tee_time_for_update = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2026, 10, 9), "tee_time": time(16, 0),
        "is_available": True, "is_cancelled": False, "current_players": 0, "max_players": 4,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 10, 6, 0)):
        with pytest.raises(HTTPException) as exc_info:
            await manager.starter_book_tee_time("tt1", {"account_id": "a1"}, created_by="s1")
    assert exc_info.value.status_code == 400
    service.repository.atomic_reserve_slots.assert_not_awaited()


def _check_in_row(**overrides):
    row = {
        "id": "b1", "booking_status": "confirmed", "payment_id": "p1", "payment_status": "completed",
        "tee_date": date(2026, 10, 10), "tee_time": time(9, 0), "tee_time_is_cancelled": False,
        "is_manual": False,
    }
    row.update(overrides)
    return row


async def test_starter_check_in_only_on_tee_date(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    mock_db.select = AsyncMock(return_value=[_check_in_row(tee_date=date(2026, 10, 11))])
    manager.service.repository.record_starter_check_in = AsyncMock()
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 10, 8, 0)):
        with pytest.raises(HTTPException) as exc_info:
            await manager.starter_check_in_booking("b1", checked_in_by="s1")
    assert exc_info.value.status_code == 400
    manager.service.repository.record_starter_check_in.assert_not_awaited()


async def test_starter_check_in_rejects_cancelled_tee_time(mock_db):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    mock_db.select = AsyncMock(return_value=[_check_in_row(tee_time_is_cancelled=True)])
    manager.service.repository.record_starter_check_in = AsyncMock()
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 10, 8, 0)):
        with pytest.raises(HTTPException):
            await manager.starter_check_in_booking("b1", checked_in_by="s1")
    manager.service.repository.record_starter_check_in.assert_not_awaited()


async def test_starter_check_in_same_lagos_day_succeeds(mock_db):
    manager = TeeTimeManager(mock_db)
    checked_in_at = datetime(2026, 10, 10, 7, tzinfo=timezone.utc)
    mock_db.select = AsyncMock(side_effect=[
        [_check_in_row()],
        [_check_in_row(starter_checked_in_at=checked_in_at, starter_checked_in_by="s1")],
    ])
    manager.service.repository.record_starter_check_in = AsyncMock()
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 10, 8, 0)):
        await manager.starter_check_in_booking("b1", checked_in_by="s1")
    manager.service.repository.record_starter_check_in.assert_awaited_once()


async def test_repeated_starter_check_in_preserves_original_audit(mock_db):
    manager = TeeTimeManager(mock_db)
    checked_in_at = datetime(2026, 10, 10, 7, tzinfo=timezone.utc)
    mock_db.select = AsyncMock(return_value=[_check_in_row(
        starter_checked_in_at=checked_in_at,
        starter_checked_in_by="first-starter",
        starter_check_in_notes="First arrival",
    )])
    manager.service.repository.record_starter_check_in = AsyncMock()
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 10, 12, 0)):
        booking = await manager.starter_check_in_booking(
            "b1", checked_in_by="second-starter", notes="Repeat from another desk",
        )
    manager.service.repository.record_starter_check_in.assert_not_awaited()
    assert booking["is_starter_checked_in"]
    assert booking["starter_checked_in_by"] == "first-starter"
    assert booking["starter_check_in_notes"] == "First arrival"


async def test_club_now_defaults_to_lagos(monkeypatch):
    from src.modules.tee_time.service import _club_now
    from zoneinfo import ZoneInfo

    monkeypatch.delenv("CLUB_TIMEZONE", raising=False)
    monkeypatch.delenv("TZ", raising=False)
    expected = datetime.now(ZoneInfo("Africa/Lagos")).replace(tzinfo=None)
    assert abs((_club_now() - expected).total_seconds()) < 5
    assert _club_now().tzinfo is None


async def test_reminders_use_lagos_local_window(mock_db):
    """09:00 Lagos tee time, 60-minute reminder: due at 08:00 Lagos (07:00 UTC).
    The window passed to SQL must be Lagos wall-clock, not UTC."""
    manager = TeeTimeManager(mock_db)
    service = manager.service
    lagos_now = datetime(2026, 10, 10, 8, 0)
    service.repository.fetch_bookings_for_reminders = AsyncMock(return_value=[])
    service.repository.fetch_bookings_starting_soon = AsyncMock(return_value=[])
    with patch("src.modules.tee_time.service._club_now", return_value=lagos_now), patch(
        "src.modules.tee_time.service.settings_service.get_cronjob_settings",
        new_callable=AsyncMock,
        return_value={"tee_time_reminder_offsets_minutes": [60], "tee_time_reminder_dispatch_window_minutes": 5},
    ):
        await service.send_upcoming_tee_time_reminders()
    offset, window_start, window_end, today, tomorrow = service.repository.fetch_bookings_for_reminders.await_args.args
    assert offset == 60
    assert window_start <= datetime(2026, 10, 10, 9, 0) - timedelta(minutes=60) <= window_end
    assert window_start == datetime(2026, 10, 10, 7, 55)
    assert today == date(2026, 10, 10)


async def test_generate_tee_times_does_not_overwrite_existing(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    manager.service.repository.insert_tee_times_skip_existing = AsyncMock(return_value=2)
    result = await manager.generate_tee_times({
        "start_date": "2030-01-02", "end_date": "2030-01-02",
        "start_time": "08:00", "end_time": "10:00", "time_interval_minutes": 30,
        "member_base_price": 1000.0, "non_member_base_price": 2000.0,
    })
    assert result == {"count": 5, "created": 2, "skipped_existing": 3}


async def test_insert_tee_times_skip_existing_sql():
    from src.modules.tee_time.repository import TeeTimeRepository
    db = AsyncMock()
    db.select = AsyncMock(return_value=[{"id": "n1"}])
    repo = TeeTimeRepository(db)
    rows = [
        {"tee_date": date(2030, 1, 4), "tee_time": time(15, 0), "notes": "Kitty 3:00", "time_slot": "afternoon"},
        {"tee_date": date(2030, 1, 4), "tee_time": time(15, 10), "notes": None, "time_slot": "afternoon"},
    ]
    inserted = await repo.insert_tee_times_skip_existing(rows)
    sql, params = db.select.await_args.args
    assert "ON CONFLICT (tee_date, tee_time) DO NOTHING" in sql
    assert "DO UPDATE" not in sql
    assert len(params) == 2 * 19  # fixed column list, nulls kept aligned
    assert inserted == 1


async def test_get_expired_pending_bookings_query_covers_all_rows():
    from src.modules.tee_time.repository import TeeTimeRepository
    db = AsyncMock()
    db.select = AsyncMock(return_value=[{"id": "b1"}, {"id": "b2"}])
    repo = TeeTimeRepository(db)
    now = datetime.now(timezone.utc)
    rows = await repo.get_expired_pending_bookings(now, 5)
    sql, params = db.select.await_args.args
    assert "LIMIT" not in sql.upper()
    assert "COALESCE" in sql and "booking_date + make_interval" in sql
    assert params == (now, 5)
    assert len(rows) == 2


async def test_cleanup_expired_bookings_cancels_only_pending(mock_db):
    manager = TeeTimeManager(mock_db)
    service = manager.service
    service.repository.get_expired_pending_bookings = AsyncMock(
        return_value=[{"id": f"b{i}", "account_id": "a1"} for i in range(120)]
    )
    service.cancel_tee_time_booking = AsyncMock(side_effect=[True] * 119 + [False])
    service.notification_service.publish_user_notification = AsyncMock()
    result = await service.cleanup_expired_bookings()
    assert result["cleaned"] == 119
    assert service.cancel_tee_time_booking.await_count == 120
    assert all(c.kwargs["only_if_pending"] is True for c in service.cancel_tee_time_booking.await_args_list)


async def test_cancel_only_if_pending_skips_confirmed_booking(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.cancel_booking_if_active = AsyncMock(return_value=None)
    repo.get_data = AsyncMock(return_value={"id": "b1", "booking_status": "confirmed"})
    repo.release_slots = AsyncMock()
    assert await manager.service.cancel_tee_time_booking("b1", "expired", only_if_pending=True) is False
    repo.release_slots.assert_not_awaited()


async def test_wallet_booking_is_confirmed_in_one_transaction(mock_db, sample_account_id):
    manager = TeeTimeManager(_tx_db(mock_db))
    service = manager.service
    repo = service.repository
    repo.get_data = AsyncMock(side_effect=[{"id": sample_account_id, "email": "x@example.com"}, {"id": "ptype"}])
    repo.get_tee_time_for_update = AsyncMock(return_value={
        "id": "tt1", "is_available": True, "is_cancelled": False, "current_players": 0, "max_players": 4,
        "member_base_price": Decimal("1000"), "non_member_base_price": Decimal("2000"), "discount_percentage": Decimal("0"),
    })
    repo.atomic_reserve_slots = AsyncMock(return_value=True)
    repo.release_slots = AsyncMock()
    repo.check_active_membership = AsyncMock(return_value=False)
    repo.count_active_bookings_for_account_on_date = AsyncMock(return_value=0)
    repo.create_data = AsyncMock(return_value={"id": "b1"})
    service.payment_manager.pay_from_wallet = AsyncMock(return_value={
        "payment_id": "p1", "payment_reference": "WALLET_1", "status": "success",
    })
    service.confirm_payment_and_booking = AsyncMock(return_value={"status": "success"})
    service.notification_service.publish_user_notification = AsyncMock()
    service.notification_service.notify_tee_time_update = AsyncMock()

    result = await manager.book_tee_time({
        "tee_time_id": "tt1", "account_id": sample_account_id, "players_count": 1, "provider": "wallet",
    })
    assert result["booking_id"] == "b1"
    assert service.payment_manager.pay_from_wallet.await_args.kwargs["refund_on_failure"] is False
    inserted = repo.create_data.await_args.args[1]
    assert inserted["booking_status"] == "confirmed"
    assert "payment_expires_at" not in inserted
    repo.release_slots.assert_not_awaited()
    # no "complete payment within 5 minutes" nudge for wallet bookings
    service.notification_service.publish_user_notification.assert_not_awaited()


async def test_wallet_booking_insert_failure_rolls_back_and_releases(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = TeeTimeManager(mock_db)
    service = manager.service
    repo = service.repository
    exits = []

    class _Tx:
        async def __aenter__(self):
            return None

        async def __aexit__(self, exc_type, exc, tb):
            exits.append(exc_type)
            return False

    mock_db.transaction = Mock(side_effect=lambda: _Tx())
    repo.get_data = AsyncMock(side_effect=[{"id": sample_account_id, "email": "x@example.com"}, {"id": "ptype"}])
    repo.get_tee_time_for_update = AsyncMock(return_value={
        "id": "tt1", "is_available": True, "is_cancelled": False, "current_players": 0, "max_players": 4,
        "member_base_price": Decimal("1000"), "non_member_base_price": Decimal("2000"), "discount_percentage": Decimal("0"),
    })
    repo.atomic_reserve_slots = AsyncMock(return_value=True)
    repo.release_slots = AsyncMock()
    repo.check_active_membership = AsyncMock(return_value=False)
    repo.count_active_bookings_for_account_on_date = AsyncMock(return_value=0)
    repo.create_data = AsyncMock(side_effect=RuntimeError("insert failed"))
    service.payment_manager.pay_from_wallet = AsyncMock(return_value={"payment_id": "p1", "payment_reference": "W", "status": "success"})

    with pytest.raises(HTTPException) as exc_info:
        await manager.book_tee_time({
            "tee_time_id": "tt1", "account_id": sample_account_id, "players_count": 1, "provider": "wallet",
        })
    assert exc_info.value.status_code == 500
    # the wallet transaction (debit + payment + booking) saw the exception -> rollback
    assert exits[-1] is RuntimeError
    repo.release_slots.assert_awaited_once_with("tt1", 1)


async def test_book_endpoint_ignores_account_allocations_for_golfer(mock_db, mock_request):
    from src.modules.tee_time.router import book_tee_time

    mock_request.state.current_user = {"sub": "golfer1", "account_type": "golfer"}
    mock_request.json = AsyncMock(return_value={"players_count": 1, "account_allocations": [{"payment_account_id": "evil", "allocation_percentage": 100}]})
    with patch("src.modules.tee_time.router.TeeTimeManager") as mgr:
        mgr.return_value.book_tee_time = AsyncMock(return_value={"booking_id": "b1"})
        await book_tee_time("tt1", mock_request, mock_db)
        sent = mgr.return_value.book_tee_time.await_args.args[0]
    assert "account_allocations" not in sent


async def test_book_endpoint_keeps_account_allocations_for_staff(mock_db, mock_request):
    from src.modules.tee_time.router import book_tee_time

    mock_request.state.current_user = {"sub": "staff1", "account_type": "staff"}
    allocations = [{"payment_account_id": "acc", "allocation_percentage": 100}]
    mock_request.json = AsyncMock(return_value={"players_count": 1, "account_allocations": allocations})
    with patch("src.modules.tee_time.router.TeeTimeManager") as mgr:
        mgr.return_value.book_tee_time = AsyncMock(return_value={"booking_id": "b1"})
        await book_tee_time("tt1", mock_request, mock_db)
        sent = mgr.return_value.book_tee_time.await_args.args[0]
    assert sent["account_allocations"] == allocations


# ---------------------------------------------------------------------------
# Client-approved booking/money rules: per-seat pricing, cancellation &
# wallet refunds, closures, starter check-in window.
# ---------------------------------------------------------------------------

_RULES = {
    "max_players_per_tee_time": 4,
    "max_bookings_per_account_per_day": 4,
    "booking_cancellation_hours": 24,
}


def _rules_patch(overrides=None, rules=None):
    """Patch settings reads the tee-time service makes."""
    settings = Mock()
    settings.get_booking_settings = AsyncMock(return_value=dict(rules or _RULES))
    overrides = overrides or {}
    settings.get_payment_tee_time_override = AsyncMock(side_effect=lambda acc: overrides.get(acc))
    settings.get_tee_time_closure = AsyncMock(return_value=None)
    settings.get_tee_time_day_pricing = AsyncMock(return_value={
        day: {"is_open": day != "monday", "member_price": 1000.0, "non_member_price": 10000.0,
              "closed_reason": "Course maintenance"}
        for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    })
    return patch("src.modules.tee_time.service.settings_service", settings)


_SLOT = {
    "id": "tt1", "tee_date": date(2026, 10, 20), "tee_time": time(9, 0),
    "is_available": True, "is_cancelled": False, "current_players": 0, "max_players": 4,
    "member_base_price": Decimal("3000"), "non_member_base_price": Decimal("13000"),
    "discount_percentage": Decimal("0"),
}


async def test_seat_pricing_member_nonmember_guest_and_unnamed(mock_db):
    service = _svc(mock_db)
    members = {"booker", "m2"}
    service.repository.check_active_membership = AsyncMock(side_effect=lambda acc, d: acc in members)
    with _rules_patch():
        pricing = await service.compute_seat_pricing(
            _SLOT, "booker", 4,
            [{"account_id": "m2"}, {"account_id": "nm3"}, {"name": "Guest Four"}],
        )
    tiers = [(s["kind"], s["price_tier"], s["price"]) for s in pricing["seats"]]
    assert tiers == [
        ("booker", "member", 3000.0),
        ("player", "member", 3000.0),
        ("player", "non_member", 13000.0),
        ("guest", "non_member", 13000.0),
    ]
    assert pricing["total"] == 32000.0
    assert pricing["member_seats"] == 2 and pricing["non_member_seats"] == 2
    # membership checked on the tee date, not today
    assert service.repository.check_active_membership.await_args.args[1] == date(2026, 10, 20)


async def test_seat_pricing_unnamed_seats_pay_non_member_even_for_member_booker(mock_db):
    service = _svc(mock_db)
    service.repository.check_active_membership = AsyncMock(return_value=True)
    with _rules_patch():
        pricing = await service.compute_seat_pricing(_SLOT, "booker", 3, None)
    assert [s["price"] for s in pricing["seats"]] == [3000.0, 13000.0, 13000.0]
    assert pricing["total"] == 29000.0
    # duplicates of the booker are not double-counted as a named player
    with _rules_patch():
        pricing = await service.compute_seat_pricing(_SLOT, "booker", 2, [{"account_id": "booker"}])
    assert [s["kind"] for s in pricing["seats"]] == ["booker", "unnamed"]


async def test_seat_pricing_override_applies_to_that_golfers_seat_only(mock_db):
    service = _svc(mock_db)
    service.repository.check_active_membership = AsyncMock(return_value=False)
    with _rules_patch(overrides={"vip": 500}):
        pricing = await service.compute_seat_pricing(_SLOT, "booker", 3, [{"account_id": "vip"}])
    assert [(s["price_tier"], s["price"]) for s in pricing["seats"]] == [
        ("non_member", 13000.0), ("override", 500.0), ("non_member", 13000.0),
    ]
    assert pricing["total"] == 26500.0
    with _rules_patch(overrides={"booker": 7000}):
        pricing = await service.compute_seat_pricing(_SLOT, "booker", 2, None)
    # booker's override is a per-seat price, not the booking total
    assert pricing["total"] == 20000.0


async def test_seat_pricing_missing_member_price_rejected(mock_db):
    from fastapi import HTTPException
    service = _svc(mock_db)
    service.repository.check_active_membership = AsyncMock(return_value=True)
    with _rules_patch():
        with pytest.raises(HTTPException) as exc_info:
            await service.compute_seat_pricing({**_SLOT, "member_base_price": None}, "booker", 1, None)
    assert exc_info.value.status_code == 400


async def test_book_tee_time_charges_server_side_seat_total(mock_db, sample_account_id):
    manager = TeeTimeManager(_tx_db(mock_db))
    service = manager.service
    repo = service.repository
    repo.get_data = AsyncMock(side_effect=[{"id": sample_account_id, "email": "x@example.com"}, {"id": "ptype"}])
    repo.get_tee_time_for_update = AsyncMock(return_value=dict(_SLOT))
    repo.atomic_reserve_slots = AsyncMock(return_value=True)
    repo.release_slots = AsyncMock()
    repo.check_active_membership = AsyncMock(side_effect=lambda acc, d: acc in {sample_account_id, "m2"})
    repo.count_active_bookings_for_account_on_date = AsyncMock(return_value=0)
    repo.create_data = AsyncMock(return_value={"id": "b1"})
    service._persist_booking_players = AsyncMock()
    service._ensure_booking_open = AsyncMock()
    service.payment_manager.initialize_payment = AsyncMock(return_value={
        "payment_id": "p1", "payment_reference": "r1", "status": "pending",
    })
    with _rules_patch(), patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 10, 8, 0)):
        result = await manager.book_tee_time({
            "tee_time_id": "tt1", "account_id": sample_account_id, "players_count": 3,
            "players": [{"account_id": "m2"}], "total_amount": 1,  # client total ignored
        })
    assert service.payment_manager.initialize_payment.await_args.kwargs["amount"] == 19000.0
    inserted = repo.create_data.await_args_list[0].args[1]
    assert inserted["total_price"] == Decimal("19000.0")
    assert [s["price_tier"] for s in inserted["price_breakdown"]["seats"]] == ["member", "member", "non_member"]
    assert result["total_amount"] == 19000.0
    assert result["price_breakdown"]["total"] == 19000.0


async def test_quote_endpoint_parses_player_ids_and_blocks_foreign_account(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.tee_time.router import quote_tee_time

    mock_request.state.current_user = {"sub": "golfer1", "account_type": "golfer"}
    with patch("src.modules.tee_time.router.TeeTimeManager") as mgr:
        mgr.return_value.quote_tee_time = AsyncMock(return_value={"total": 1})
        await quote_tee_time("tt1", mock_request, players=3, players_count=None,
                             player_ids=["a,b", "b"], account_id=None, db=mock_db)
        args = mgr.return_value.quote_tee_time.await_args.args
    assert args == ("tt1", "golfer1", 3, [{"account_id": "a"}, {"account_id": "b"}])

    with pytest.raises(HTTPException) as exc_info:
        await quote_tee_time("tt1", mock_request, players=1, players_count=None,
                             player_ids=None, account_id="someone-else", db=mock_db)
    assert exc_info.value.status_code == 403


async def test_quote_includes_cancellation_policy(mock_db):
    service = _svc(mock_db)
    service.repository.get_data = AsyncMock(return_value=dict(_SLOT))
    service.repository.check_active_membership = AsyncMock(return_value=False)
    with _rules_patch():
        quote = await service.quote_tee_time("tt1", "a1", 2, [])
    assert quote["total"] == 26000.0
    assert quote["cancellation_policy"]["free_cancellation_hours"] == 24
    assert "refunded to your wallet" in quote["cancellation_policy"]["text"]
    assert "_total_decimal" not in quote


async def test_quote_flags_players_already_in_the_tee_time(mock_db):
    service = _svc(mock_db)
    service.repository.get_data = AsyncMock(return_value=dict(_SLOT))
    service.repository.check_active_membership = AsyncMock(return_value=False)
    service.repository.find_accounts_already_in_tee_time = AsyncMock(
        return_value=[{"id": "mr-a", "first_name": "Mr", "last_name": "A"}]
    )
    with _rules_patch():
        quote = await service.quote_tee_time("tt1", "mr-b", 2, [{"account_id": "mr-a"}])
    args = service.repository.find_accounts_already_in_tee_time.await_args.args
    assert args == ("tt1", ["mr-b", "mr-a"], "mr-b")
    assert quote["already_booked"] == [{"account_id": "mr-a", "name": "Mr A"}]
    assert quote["is_bookable"] is False


async def test_quote_without_conflicts_stays_bookable(mock_db):
    service = _svc(mock_db)
    service.repository.get_data = AsyncMock(return_value=dict(_SLOT))
    service.repository.check_active_membership = AsyncMock(return_value=False)
    service.repository.find_accounts_already_in_tee_time = AsyncMock(return_value=[])
    service._booking_opens_at = AsyncMock(return_value=None)
    with _rules_patch():
        quote = await service.quote_tee_time("tt1", "mr-b", 1, [])
    assert quote["already_booked"] == []
    assert quote["is_bookable"] is True


# -- cancellation & refunds --------------------------------------------------

def _cancel_ctx(**overrides):
    ctx = {
        "id": "b1", "tee_time_id": "tt1", "account_id": "a1", "booking_status": "confirmed",
        "players_count": 2, "total_price": Decimal("26000"), "payment_id": "p1",
        "payment_status": "completed", "payment_amount": Decimal("26000"),
        "tee_date": date(2026, 10, 20), "tee_time": time(9, 0), "starter_checked_in_at": None,
    }
    ctx.update(overrides)
    return ctx


def _cancel_service(mock_db, ctx):
    service = _svc(mock_db)
    repo = service.repository
    repo.lock_booking_cancellation_context = AsyncMock(return_value=ctx)
    repo.get_booking_cancellation_context = AsyncMock(return_value=ctx)
    repo.cancel_booking_if_active = AsyncMock(return_value={
        "id": ctx["id"], "tee_time_id": ctx["tee_time_id"], "players_count": ctx["players_count"],
    })
    repo.release_slots = AsyncMock(return_value={"current_players": 0, "max_players": 4, "is_available": True})
    repo.mark_booking_cancel_audit = AsyncMock()
    service.payment_manager.refund_payment_to_wallet = AsyncMock(return_value={
        "payment_id": "p1", "refund_amount": 26000.0, "status": "refunded", "wallet_balance": 26000.0,
    })
    return service


def _at(dt):
    return patch("src.modules.tee_time.service._club_now", return_value=dt)


async def test_golfer_cancel_more_than_24h_out_refunds_to_wallet(mock_db):
    service = _cancel_service(mock_db, _cancel_ctx())
    with _rules_patch(), _at(datetime(2026, 10, 19, 8, 59)):
        result = await service.cancel_booking_with_policy("b1", actor_id="a1", is_staff=False)
    assert result["refunded"] is True and result["refund_amount"] == 26000.0
    refund = service.payment_manager.refund_payment_to_wallet
    assert refund.await_args.args[:2] == ("p1", "a1")
    service.repository.release_slots.assert_awaited_once_with("tt1", 2)
    audit = service.repository.mark_booking_cancel_audit.await_args.kwargs
    assert audit["refund_amount"] == Decimal("26000.0") and audit["cancelled_by"] == "a1"
    msg = service.notification_service.publish_user_notification.await_args.kwargs["message"]
    assert "refunded to your wallet" in msg


async def test_golfer_cancel_within_24h_requires_accepting_no_refund(mock_db):
    from fastapi import HTTPException
    service = _cancel_service(mock_db, _cancel_ctx())
    with _rules_patch(), _at(datetime(2026, 10, 19, 9, 30)):
        with pytest.raises(HTTPException) as exc_info:
            await service.cancel_booking_with_policy("b1", actor_id="a1", is_staff=False)
    assert exc_info.value.status_code == 409
    service.repository.cancel_booking_if_active.assert_not_awaited()

    with _rules_patch(), _at(datetime(2026, 10, 19, 9, 30)):
        result = await service.cancel_booking_with_policy(
            "b1", actor_id="a1", is_staff=False, accept_no_refund=True
        )
    assert result["refunded"] is False and result["within_no_refund_window"] is True
    service.payment_manager.refund_payment_to_wallet.assert_not_awaited()


async def test_cancellation_window_hours_come_from_settings(mock_db):
    service = _cancel_service(mock_db, _cancel_ctx())
    rules = {**_RULES, "booking_cancellation_hours": 48}
    with _rules_patch(rules=rules), _at(datetime(2026, 10, 18, 12, 0)):  # 45h out
        quote = await service.get_cancellation_quote("b1")
    assert quote["free_cancellation_hours"] == 48
    assert quote["refund_eligible"] is False and quote["within_no_refund_window"] is True


async def test_golfer_cannot_cancel_after_check_in_or_tee_time(mock_db):
    from fastapi import HTTPException
    service = _cancel_service(mock_db, _cancel_ctx(starter_checked_in_at=datetime(2026, 10, 20, 8, 30)))
    with _rules_patch(), _at(datetime(2026, 10, 20, 8, 40)):
        with pytest.raises(HTTPException) as exc_info:
            await service.cancel_booking_with_policy("b1", actor_id="a1", accept_no_refund=True)
    assert exc_info.value.status_code == 400

    service = _cancel_service(mock_db, _cancel_ctx())
    with _rules_patch(), _at(datetime(2026, 10, 20, 9, 5)):
        with pytest.raises(HTTPException):
            await service.cancel_booking_with_policy("b1", actor_id="a1", accept_no_refund=True)
    service.repository.cancel_booking_if_active.assert_not_awaited()


async def test_unpaid_pending_booking_cancels_without_refund(mock_db):
    service = _cancel_service(mock_db, _cancel_ctx(booking_status="pending", payment_status="pending"))
    with _rules_patch(), _at(datetime(2026, 10, 20, 8, 0)):
        result = await service.cancel_booking_with_policy("b1", actor_id="a1")
    assert result["refunded"] is False
    service.payment_manager.refund_payment_to_wallet.assert_not_awaited()


async def test_staff_can_grant_refund_inside_window_with_reason(mock_db):
    from fastapi import HTTPException
    service = _cancel_service(mock_db, _cancel_ctx())
    with _rules_patch(), _at(datetime(2026, 10, 20, 7, 0)):
        with pytest.raises(HTTPException) as exc_info:  # reason is mandatory
            await service.cancel_booking_with_policy("b1", actor_id="s1", is_staff=True, refund_to_wallet=True)
        assert exc_info.value.status_code == 400
        result = await service.cancel_booking_with_policy(
            "b1", actor_id="s1", is_staff=True, reason="Medical emergency", refund_to_wallet=True
        )
    assert result["refunded"] is True
    kwargs = service.payment_manager.refund_payment_to_wallet.await_args.kwargs
    assert kwargs["refunded_by"] == "s1" and kwargs["context"]["refund_trigger"] == "staff_cancel"


async def test_staff_override_needed_after_check_in(mock_db):
    from fastapi import HTTPException
    ctx = _cancel_ctx(starter_checked_in_at=datetime(2026, 10, 20, 8, 30))
    service = _cancel_service(mock_db, ctx)
    with _rules_patch(), _at(datetime(2026, 10, 20, 9, 30)):
        with pytest.raises(HTTPException):
            await service.cancel_booking_with_policy(
                "b1", actor_id="s1", is_staff=True, reason="Rain", refund_to_wallet=True
            )
        result = await service.cancel_booking_with_policy(
            "b1", actor_id="s1", is_staff=True, reason="Rain", refund_to_wallet=True, override=True
        )
    assert result["refunded"] is True


async def test_refund_failure_propagates_so_cancel_rolls_back(mock_db):
    service = _cancel_service(mock_db, _cancel_ctx())
    service.payment_manager.refund_payment_to_wallet = AsyncMock(side_effect=RuntimeError("wallet down"))
    with _rules_patch(), _at(datetime(2026, 10, 18, 9, 0)):
        with pytest.raises(RuntimeError):
            await service.cancel_booking_with_policy("b1", actor_id="a1")
    service.notification_service.publish_user_notification.assert_not_awaited()


async def test_cancel_endpoint_staff_path_passes_flags(mock_db, mock_request):
    from src.modules.tee_time.router import cancel_booking

    mock_request.state.current_user = {"sub": "s1", "account_type": "staff"}
    mock_request.json = AsyncMock(return_value={"reason": "Club event", "refund_to_wallet": True, "override": "true"})
    with patch("src.modules.tee_time.router.TeeTimeManager") as mgr:
        mgr.return_value.get_data = AsyncMock(return_value={"id": "b1", "account_id": "a1"})
        mgr.return_value.cancel_booking_with_policy = AsyncMock(return_value={"refunded": True})
        await cancel_booking("b1", mock_request, mock_db)
        kwargs = mgr.return_value.cancel_booking_with_policy.await_args.kwargs
    assert kwargs == {
        "actor_id": "s1", "is_staff": True, "reason": "Club event",
        "refund_to_wallet": True, "override": True,
    }


async def test_cancel_endpoint_forbids_other_golfers(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.tee_time.router import cancel_booking

    mock_request.state.current_user = {"sub": "intruder", "account_type": "golfer"}
    with patch("src.modules.tee_time.router.TeeTimeManager") as mgr:
        mgr.return_value.get_data = AsyncMock(return_value={"id": "b1", "account_id": "a1"})
        mgr.return_value.cancel_booking_with_policy = AsyncMock()
        with pytest.raises(HTTPException) as exc_info:
            await cancel_booking("b1", mock_request, mock_db)
    assert exc_info.value.status_code == 403
    mgr.return_value.cancel_booking_with_policy.assert_not_awaited()


# -- closures ----------------------------------------------------------------

async def test_apply_closure_cancels_and_refunds_paid_bookings(mock_db):
    service = _svc(mock_db)
    repo = service.repository
    repo.get_future_tee_times_for_closure = AsyncMock(return_value=[
        {"id": "tt1", "tee_date": date(2026, 10, 20), "tee_time": time(9, 0), "cancellation_reason": None},
    ])
    repo.mark_tee_times_cancelled = AsyncMock()
    repo.get_active_bookings_for_tee_times = AsyncMock(return_value=[{"id": "b1"}, {"id": "b2"}])
    paid = {"b1": True, "b2": False}
    # The refund decision is made inside cancel_booking_with_policy under the
    # booking row lock ("refund if paid"), not from a pre-read.
    service._booking_is_paid = AsyncMock(side_effect=AssertionError("pre-lock paid check"))
    service.cancel_booking_with_policy = AsyncMock(side_effect=lambda bid, **kw: {
        "refunded": paid[bid], "refund_amount": 26000.0 if paid[bid] else 0,
    })
    with _rules_patch(), _at(datetime(2026, 10, 10, 12, 0)):
        summary = await service.apply_closure(tee_time_ids=["tt1"], reason="Flooded fairways", actor_id="s1")
    assert summary["bookings_cancelled"] == 2
    assert summary["bookings_refunded"] == 1 and summary["refunded_total"] == 26000.0
    repo.mark_tee_times_cancelled.assert_not_awaited()  # slot already cancelled by the caller
    first = service.cancel_booking_with_policy.await_args_list[0]
    assert first.kwargs["is_staff"] is True and first.kwargs["override"] is True
    assert first.kwargs["notification_reason"] == "Flooded fairways"
    assert first.kwargs["refund_if_paid"] is True and "refund_to_wallet" not in first.kwargs
    assert first.kwargs["cancellation_source"] == "closure"


async def test_apply_closure_weekday_must_be_closed_and_uses_closed_reason(mock_db):
    from fastapi import HTTPException
    service = _svc(mock_db)
    repo = service.repository
    repo.get_future_tee_times_for_closure = AsyncMock(return_value=[])
    repo.get_active_bookings_for_tee_times = AsyncMock(return_value=[])
    with _rules_patch(), _at(datetime(2026, 10, 10, 12, 0)):
        with pytest.raises(HTTPException) as exc_info:
            await service.apply_closure(weekday="tuesday")
        assert exc_info.value.status_code == 400
        summary = await service.apply_closure(weekday="monday")
    assert summary["reason"] == "Course maintenance"
    args = repo.get_future_tee_times_for_closure.await_args.args
    assert args[0] == date(2026, 10, 10) and args[2] == 1  # Postgres DOW for Monday


async def test_apply_closure_date_range_cancels_slots(mock_db):
    service = _svc(mock_db)
    repo = service.repository
    repo.get_future_tee_times_for_closure = AsyncMock(return_value=[
        {"id": "tt1", "tee_date": date(2026, 10, 15), "tee_time": time(9, 0)},
        {"id": "tt0", "tee_date": date(2026, 10, 10), "tee_time": time(7, 0)},  # already played
    ])
    repo.mark_tee_times_cancelled = AsyncMock(return_value=1)
    repo.get_active_bookings_for_tee_times = AsyncMock(return_value=[])
    with _rules_patch(), _at(datetime(2026, 10, 10, 12, 0)):
        summary = await service.apply_closure(start_date="2026-10-10", end_date="2026-10-16", reason="Tournament")
    repo.mark_tee_times_cancelled.assert_awaited_once_with(["tt1"], "Tournament")
    assert summary["tee_times_affected"] == 1


async def test_cancelling_a_tee_time_applies_closure(mock_db):
    service = _svc(mock_db)
    repo = service.repository
    repo.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2026, 10, 20), "tee_time": time(9, 0),
        "current_players": 2, "max_players": 4, "is_cancelled": False,
    })
    repo.update_data = AsyncMock(return_value={"id": "tt1", "is_cancelled": True})
    service.apply_closure = AsyncMock(return_value={"bookings_cancelled": 1})
    result = await service.update_tee_time(
        "tt1", {"is_cancelled": True, "cancellation_reason": "Lightning"}, actor_id="s1"
    )
    service.apply_closure.assert_awaited_once_with(tee_time_ids=["tt1"], reason="Lightning", actor_id="s1")
    assert result["closure"] == {"bookings_cancelled": 1}

    repo.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2026, 10, 20), "tee_time": time(9, 0),
        "current_players": 0, "max_players": 4, "is_cancelled": True,
    })
    service.apply_closure.reset_mock()
    await service.update_tee_time("tt1", {"is_cancelled": True, "notes": "x"})
    service.apply_closure.assert_not_awaited()  # already cancelled: no re-run


async def test_closure_endpoint_requires_staff(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.tee_time.router import apply_closure_to_bookings

    mock_request.state.current_user = {"sub": "g1", "account_type": "golfer"}
    with pytest.raises(HTTPException) as exc_info:
        await apply_closure_to_bookings(mock_request, mock_db)
    assert exc_info.value.status_code == 403

    mock_request.state.current_user = {"sub": "s1", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"weekday": "monday", "reason": "Maintenance"})
    with patch("src.modules.tee_time.router.TeeTimeManager") as mgr:
        mgr.return_value.apply_closure = AsyncMock(return_value={"bookings_cancelled": 0, "bookings_refunded": 0})
        await apply_closure_to_bookings(mock_request, mock_db)
        kwargs = mgr.return_value.apply_closure.await_args.kwargs
    assert kwargs["weekday"] == "monday" and kwargs["reason"] == "Maintenance" and kwargs["actor_id"] == "s1"


# -- starter check-in window -------------------------------------------------

async def _check_in_at(mock_db, now, **kwargs):
    manager = TeeTimeManager(mock_db)
    mock_db.select = AsyncMock(side_effect=[
        [_check_in_row()],
        [_check_in_row(starter_checked_in_at=datetime(2026, 10, 10, 7, tzinfo=timezone.utc))],
    ])
    manager.service.repository.record_starter_check_in = AsyncMock()
    with _rules_patch(), _at(now):
        await manager.starter_check_in_booking("b1", checked_in_by="s1", **kwargs)
    return manager.service.repository.record_starter_check_in


async def test_check_in_window_opens_60_minutes_before(mock_db):
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await _check_in_at(mock_db, datetime(2026, 10, 10, 7, 59))
    assert exc_info.value.status_code == 400
    # Coded so the admin offers the staff override only for window errors.
    assert exc_info.value.detail["code"] == "CHECK_IN_WINDOW"
    assert exc_info.value.detail["message"].startswith("Check-in opens at")
    update = await _check_in_at(mock_db, datetime(2026, 10, 10, 8, 0))
    update.assert_awaited_once()


async def test_check_in_window_closes_30_minutes_after(mock_db):
    from fastapi import HTTPException
    update = await _check_in_at(mock_db, datetime(2026, 10, 10, 9, 30))
    update.assert_awaited_once()
    with pytest.raises(HTTPException):
        await _check_in_at(mock_db, datetime(2026, 10, 10, 9, 31))


async def test_check_in_force_override_staff_only_with_reason(mock_db):
    from fastapi import HTTPException
    late = datetime(2026, 10, 10, 10, 15)
    with pytest.raises(HTTPException) as exc_info:  # starter can't force
        await _check_in_at(mock_db, late, force=True, force_reason="Traffic", can_force=False)
    assert exc_info.value.status_code == 403
    with pytest.raises(HTTPException) as exc_info:  # reason required
        await _check_in_at(mock_db, late, force=True, force_reason="  ", can_force=True)
    assert exc_info.value.status_code == 400
    update = await _check_in_at(mock_db, late, force=True, force_reason="Traffic on 3rd Mainland",
                                can_force=True, notes="arrived")
    notes = update.await_args.args[3]
    assert "override by s1" in notes
    assert "Traffic on 3rd Mainland" in notes
    assert notes.endswith("arrived")


async def test_check_in_endpoint_passes_force_for_staff(mock_db, mock_request):
    from src.modules.tee_time.router import starter_check_in_booking

    for role, can_force in (("staff", True), ("starter", False)):
        mock_request.state.current_user = {"sub": "u1", "account_type": role}
        mock_request.json = AsyncMock(return_value={"force": True, "reason": "late bus"})
        with patch("src.modules.tee_time.router.TeeTimeManager") as mgr:
            mgr.return_value.starter_check_in_booking = AsyncMock(return_value={"id": "b1"})
            await starter_check_in_booking("b1", mock_request, mock_db)
            kwargs = mgr.return_value.starter_check_in_booking.await_args.kwargs
        assert kwargs["force"] is True and kwargs["force_reason"] == "late bus"
        assert kwargs["can_force"] is can_force


async def test_booking_settings_expose_cancellation_hours_default(mock_db):
    service = _svc(mock_db)
    with _rules_patch(rules={"max_players_per_tee_time": 4}):
        result = await service.get_booking_settings()
    assert result["booking_cancellation_hours"] == 24
    assert result["check_in_opens_minutes_before"] == 60
    assert result["check_in_closes_minutes_after"] == 30


async def test_staff_cancel_notifies_every_named_player_refund_only_to_payer(mock_db):
    service = _cancel_service(mock_db, _cancel_ctx())
    service.repository.get_booking_co_player_accounts = AsyncMock(return_value=[
        {"booking_id": "b1", "account_id": "a2", "booker_account_id": "a1", "booker_name": "Ada Obi"},
        {"booking_id": "b1", "account_id": "a3", "booker_account_id": "a1", "booker_name": "Ada Obi"},
    ])
    with _rules_patch(), _at(datetime(2026, 10, 10, 12, 0)):
        await service.cancel_booking_with_policy(
            "b1", actor_id="s1", is_staff=True, reason="Course flooded", refund_to_wallet=True,
        )
    calls = service.notification_service.publish_user_notification.await_args_list
    by_user = {c.kwargs["user_id"]: c.kwargs for c in calls}
    assert set(by_user) == {"a1", "a2", "a3"}
    assert "refunded to your wallet" in by_user["a1"]["message"]
    for pid in ("a2", "a3"):
        msg = by_user[pid]["message"]
        assert "with Ada Obi was cancelled by the club — Course flooded" in msg
        assert "refund" not in msg.lower()
        assert by_user[pid]["data"].get("refund_amount") is None
    assert len({c.kwargs["idempotency_key"] for c in calls}) == 3


async def test_golfer_cancel_tells_co_players_who_cancelled(mock_db):
    service = _cancel_service(mock_db, _cancel_ctx())
    service.repository.get_booking_co_player_accounts = AsyncMock(return_value=[
        {"booking_id": "b1", "account_id": "a2", "booker_account_id": "a1", "booker_name": "Ada Obi"},
    ])
    with _rules_patch(), _at(datetime(2026, 10, 19, 8, 59)):
        await service.cancel_booking_with_policy("b1", actor_id="a1", is_staff=False)
    calls = service.notification_service.publish_user_notification.await_args_list
    co = next(c.kwargs for c in calls if c.kwargs["user_id"] == "a2")
    assert "with Ada Obi was cancelled by Ada Obi" in co["message"]


async def test_co_player_lookup_failure_still_notifies_booker(mock_db):
    service = _cancel_service(mock_db, _cancel_ctx())
    service.repository.get_booking_co_player_accounts = AsyncMock(side_effect=RuntimeError("db"))
    with _rules_patch(), _at(datetime(2026, 10, 19, 8, 59)):
        await service.cancel_booking_with_policy("b1", actor_id="a1", is_staff=False)
    users = [c.kwargs["user_id"] for c in service.notification_service.publish_user_notification.await_args_list]
    assert users == ["a1"]


async def test_tee_time_move_notifies_named_players_once(mock_db):
    service = _svc(mock_db)
    service.repository.get_active_booking_accounts_for_tee_time = AsyncMock(
        return_value=[{"booking_id": "b1", "account_id": "a1"}, {"booking_id": "b2", "account_id": "a4"}]
    )
    service.repository.get_booking_co_player_accounts = AsyncMock(return_value=[
        {"booking_id": "b1", "account_id": "a2", "booker_account_id": "a1", "booker_name": "Ada Obi"},
        {"booking_id": "b1", "account_id": "a4", "booker_account_id": "a1", "booker_name": "Ada Obi"},
    ])
    await service._notify_booked_players_of_move("tt1", {
        "old_date": date(2030, 1, 5), "old_time": time(10, 0),
        "new_date": date(2030, 1, 5), "new_time": time(11, 30),
    })
    calls = service.notification_service.publish_user_notification.await_args_list
    users = [c.kwargs["user_id"] for c in calls]
    assert sorted(users) == ["a1", "a2", "a4"]  # a4 already told as a booker
    co = next(c.kwargs for c in calls if c.kwargs["user_id"] == "a2")
    assert "with Ada Obi has been moved" in co["message"]
    assert co["notification_type"] == "tee_time_rescheduled"


async def test_co_player_accounts_query_excludes_booker_and_guests():
    from src.modules.tee_time.repository import TeeTimeRepository

    db = AsyncMock()
    db.select = AsyncMock(return_value=[])
    await TeeTimeRepository(db).get_booking_co_player_accounts(["b1"])
    query, params = db.select.await_args.args
    assert "tee_time_booking_players" in query and "p.account_id IS NOT NULL" in query
    assert "p.account_id <> b.account_id" in query
    assert params == (["b1"],)


# ---------------------------------------------------------------------------
# Late payments only revive bookings the expiry cleanup cancelled
# ---------------------------------------------------------------------------

def _late_svc(mock_db, booking):
    service = _svc(mock_db)
    service.repository.lock_booking_for_update = AsyncMock(return_value=dict(booking))
    service.repository.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2099, 1, 1), "tee_time": time(9, 0),
        "current_players": 0, "max_players": 4, "is_cancelled": False,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    service.repository.mark_booking_cancel_audit = AsyncMock()
    service.payment_manager._notify_staff = AsyncMock()
    return service


@pytest.mark.parametrize("source,from_status,refunded", [
    ("golfer", "confirmed", True),    # golfer cancel with refund
    ("golfer", "confirmed", False),   # golfer cancel inside the no-refund window
    ("staff", "confirmed", False),
    ("closure", "confirmed", True),
    ("staff", "success", True),       # override / legacy success status
])
async def test_finalize_cancelled_after_confirmation_is_already_handled(mock_db, source, from_status, refunded):
    booking = {"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "tee_time_id": "tt1",
               "players_count": 2, "account_id": "a1", "cancellation_source": source,
               "cancelled_from_status": from_status, "cancelled_by": "x1",
               "refund_amount": Decimal("20000") if refunded else None}
    service = _late_svc(mock_db, booking)
    service.payment_manager.refund_payment_to_wallet = AsyncMock()
    with _rules_patch():
        result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "already_handled"
    service.repository.atomic_reserve_slots.assert_not_awaited()
    service.repository.lock_tee_time.assert_not_awaited()
    service.payment_manager.refund_payment_to_wallet.assert_not_awaited()
    service.payment_manager.flag_payment_for_refund.assert_not_awaited()
    mock_db.commit.assert_not_awaited()
    service.notification_service.publish_user_notification.assert_not_awaited()


async def test_finalize_legacy_non_expiry_cancel_is_already_handled(mock_db):
    """Rows cancelled before cancellation_source existed: only the cleanup's
    own system cancel may be revived."""
    booking = {"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "tee_time_id": "tt1",
               "players_count": 2, "account_id": "a1", "cancellation_reason": "Cancelled by golfer",
               "cancelled_by": "a1"}
    service = _late_svc(mock_db, booking)
    service.payment_manager.refund_payment_to_wallet = AsyncMock()
    with _rules_patch():
        result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "already_handled"
    service.repository.atomic_reserve_slots.assert_not_awaited()
    service.payment_manager.refund_payment_to_wallet.assert_not_awaited()


async def test_finalize_legacy_expiry_cancel_still_reinstated(mock_db):
    booking = {"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "tee_time_id": "tt1",
               "players_count": 2, "account_id": "a1",
               "cancellation_reason": "Payment not completed within time limit", "cancelled_by": None}
    service = _late_svc(mock_db, booking)
    mock_db.select = AsyncMock(return_value=[{"current_players": 2, "max_players": 4, "is_available": True}])
    with _rules_patch():
        result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "reinstated"
    sql, params = mock_db.commit.await_args.args
    assert "cancellation_source = CASE WHEN $3" in sql and params[2] is True


async def test_finalize_golfer_cancelled_unpaid_booking_refunds_never_reinstates(mock_db):
    booking = {"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "tee_time_id": "tt1",
               "players_count": 2, "account_id": "a1", "cancellation_source": "golfer",
               "cancelled_from_status": "pending", "cancelled_by": "a1"}
    service = _late_svc(mock_db, booking)
    service.payment_manager.refund_payment_to_wallet = AsyncMock(
        return_value={"payment_id": "p1", "refund_amount": 20000.0, "status": "refunded"}
    )
    with _rules_patch():
        result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "refunded_to_wallet"
    service.repository.atomic_reserve_slots.assert_not_awaited()  # seats free, still not re-taken
    service.repository.lock_tee_time.assert_not_awaited()
    mock_db.commit.assert_not_awaited()
    refund = service.payment_manager.refund_payment_to_wallet
    assert refund.await_args.args[:2] == ("p1", "a1")
    assert refund.await_args.kwargs["context"]["refund_trigger"] == "payment_after_cancellation"
    msg = service.notification_service.publish_user_notification.await_args.kwargs
    assert msg["user_id"] == "a1" and "already been cancelled" in msg["message"]
    service.payment_manager._notify_staff.assert_awaited_once()


async def test_finalize_staff_cancelled_unpaid_booking_refunds(mock_db):
    booking = {"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "tee_time_id": "tt1",
               "players_count": 2, "account_id": "a1", "cancellation_source": "closure",
               "cancelled_from_status": "pending", "cancelled_by": "s1"}
    service = _late_svc(mock_db, booking)
    service.payment_manager.refund_payment_to_wallet = AsyncMock(
        return_value={"payment_id": "p1", "refund_amount": 20000.0, "status": "refunded"}
    )
    with _rules_patch():
        result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "refunded_to_wallet"
    service.repository.atomic_reserve_slots.assert_not_awaited()


async def test_finalize_notifications_wait_for_commit(mock_db):
    """Inside a webhook/verify scope the refund notices are queued until the
    transaction commits, and dropped if it rolls back."""
    from src.services.payment import send_after_commit

    booking = {"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "tee_time_id": "tt1",
               "players_count": 2, "account_id": "a1", "cancellation_source": "golfer",
               "cancelled_from_status": "pending"}
    service = _late_svc(mock_db, booking)
    service.payment_manager.refund_payment_to_wallet = AsyncMock(
        return_value={"payment_id": "p1", "refund_amount": 20000.0, "status": "refunded"}
    )
    publish = service.notification_service.publish_user_notification
    with _rules_patch():
        with pytest.raises(RuntimeError):
            async with send_after_commit():
                await service.finalize_paid_booking("b1", payment_id="p1")
                raise RuntimeError("rolled back")
        publish.assert_not_awaited()

        async with send_after_commit():
            await service.finalize_paid_booking("b1", payment_id="p1")
            publish.assert_not_awaited()
        publish.assert_awaited_once()


async def test_expiry_cleanup_records_payment_expiry_source(mock_db):
    service = _svc(mock_db)
    service.repository.get_expired_pending_bookings = AsyncMock(return_value=[{"id": "b1", "account_id": "a1"}])
    service.repository.cancel_booking_if_active = AsyncMock(return_value={
        "id": "b1", "tee_time_id": "tt1", "players_count": 0,
    })
    await service.cleanup_expired_bookings()
    call = service.repository.cancel_booking_if_active.await_args
    assert call.args == ("b1", "Payment not completed within time limit")
    assert call.kwargs == {"only_if_pending": True, "cancellation_source": "payment_expiry"}


async def test_cancel_booking_if_active_records_source_and_prior_status(mock_db):
    from src.modules.tee_time.repository import TeeTimeRepository

    repo = TeeTimeRepository(mock_db)
    mock_db.select = AsyncMock(return_value=[{"id": "b1"}])
    await repo.cancel_booking_if_active("b1", "Cancelled by golfer", cancellation_source="golfer")
    sql, params = mock_db.select.await_args.args
    assert "cancellation_source = $3" in sql
    assert "cancelled_from_status = booking_status" in sql
    assert params == ("b1", "Cancelled by golfer", "golfer")


@pytest.mark.parametrize("is_staff,expected", [(False, "golfer"), (True, "staff")])
async def test_cancel_with_policy_records_source(mock_db, is_staff, expected):
    service = _cancel_service(mock_db, _cancel_ctx())
    with _rules_patch(), _at(datetime(2026, 10, 19, 8, 59)):
        await service.cancel_booking_with_policy(
            "b1", actor_id="x1", is_staff=is_staff, reason="r" if is_staff else None
        )
    assert service.repository.cancel_booking_if_active.await_args.kwargs["cancellation_source"] == expected


# -- closure refund decided under the booking lock -----------------------------

@pytest.mark.parametrize("payment_status,booking_status,refunds", [
    ("completed", "confirmed", True),
    ("pending", "pending", False),
])
async def test_closure_refund_if_paid_uses_locked_state(mock_db, payment_status, booking_status, refunds):
    ctx = _cancel_ctx(payment_status=payment_status, booking_status=booking_status)
    service = _cancel_service(mock_db, ctx)
    service._booking_is_paid = AsyncMock(side_effect=AssertionError("pre-lock read"))
    with _rules_patch(), _at(datetime(2026, 10, 19, 12, 0)):  # inside the 24h window
        result = await service._cancel_for_closure("b1", "Flooding", actor_id="s1")
    assert result["refunded"] is refunds
    assert service.payment_manager.refund_payment_to_wallet.await_count == (1 if refunds else 0)
    kwargs = service.repository.cancel_booking_if_active.await_args.kwargs
    assert kwargs["cancellation_source"] == "closure"


async def test_closure_paid_between_listing_and_lock_is_refunded(mock_db):
    """Listed while pending; paid (and confirmed) before its row lock: the
    locked state says paid, so it is refunded."""
    ctx = _cancel_ctx()  # what the lock sees: confirmed + completed
    service = _cancel_service(mock_db, ctx)
    service.repository.get_booking_cancellation_context = AsyncMock(
        return_value=_cancel_ctx(booking_status="pending", payment_status="pending")
    )
    with _rules_patch(), _at(datetime(2026, 10, 19, 12, 0)):
        result = await service._cancel_for_closure("b1", "Flooding", actor_id="s1")
    assert result["refunded"] is True


# -- re-reserving seats for a late payment -------------------------------------

async def test_re_reserve_refuses_closed_day(mock_db):
    service = _svc(mock_db)
    service.repository.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2099, 1, 5), "tee_time": time(9, 0),
        "current_players": 0, "max_players": 4, "is_cancelled": False,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    with _rules_patch() as settings:
        settings.get_tee_time_closure = AsyncMock(return_value="Course maintenance")
        ok = await service._try_re_reserve_seats({"tee_time_id": "tt1", "players_count": 2})
    assert ok is False
    service.repository.atomic_reserve_slots.assert_not_awaited()


async def test_re_reserve_refuses_cancelled_slot(mock_db):
    service = _svc(mock_db)
    service.repository.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2099, 1, 5), "tee_time": time(9, 0),
        "current_players": 0, "max_players": 4, "is_cancelled": True,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    with _rules_patch():
        assert await service._try_re_reserve_seats({"tee_time_id": "tt1", "players_count": 2}) is False
    service.repository.atomic_reserve_slots.assert_not_awaited()


async def test_late_expiry_payment_on_closed_day_refunds_instead_of_reinstating(mock_db):
    booking = {"id": "b1", "payment_id": "p1", "booking_status": "cancelled", "tee_time_id": "tt1",
               "players_count": 2, "account_id": "a1", "cancellation_source": "payment_expiry",
               "cancelled_from_status": "pending"}
    service = _late_svc(mock_db, booking)
    service.payment_manager.refund_payment_to_wallet = AsyncMock(
        return_value={"payment_id": "p1", "refund_amount": 20000.0, "status": "refunded"}
    )
    with _rules_patch() as settings:
        settings.get_tee_time_closure = AsyncMock(return_value="Course maintenance")
        result = await service.finalize_paid_booking("b1", payment_id="p1")
    assert result["outcome"] == "refunded_to_wallet"
    service.repository.atomic_reserve_slots.assert_not_awaited()


async def test_weekday_closure_marks_slots_cancelled(mock_db):
    service = _svc(mock_db)
    repo = service.repository
    repo.get_future_tee_times_for_closure = AsyncMock(return_value=[
        {"id": "tt1", "tee_date": date(2026, 10, 12), "tee_time": time(9, 0)},
    ])
    repo.mark_tee_times_cancelled = AsyncMock(return_value=1)
    repo.get_active_bookings_for_tee_times = AsyncMock(return_value=[])
    with _rules_patch(), _at(datetime(2026, 10, 10, 12, 0)):
        summary = await service.apply_closure(weekday="monday")  # closed in settings
    repo.mark_tee_times_cancelled.assert_awaited_once_with(["tt1"], "Course maintenance")
    assert summary["tee_times_cancelled"] == 1


# ---------------------------------------------------------------------------
# Member-rate seats for named co-players: starter "Present?" / collect diff
# ---------------------------------------------------------------------------


def _member_breakdown(**seat2):
    return {
        "member_price": 3000.0, "non_member_price": 13000.0, "total": 19000.0,
        "member_seats": 2, "non_member_seats": 1,
        "seats": [
            {"position": 1, "kind": "booker", "account_id": "booker", "name": None,
             "is_member": True, "price_tier": "member", "price": 3000.0},
            {"position": 2, "kind": "player", "account_id": "m2", "name": None,
             "is_member": True, "price_tier": "member", "price": 3000.0, **seat2},
            {"position": 3, "kind": "guest", "account_id": None, "name": "Guest",
             "is_member": False, "price_tier": "non_member", "price": 13000.0},
        ],
    }


def _collect_svc(mock_db, breakdown, status="confirmed", wallet_balance=50000, tee_date=None):
    from src.modules.tee_time.service import _club_now
    service = _svc(mock_db)
    booking = {"id": "b1", "account_id": "booker", "tee_time_id": "tt1",
               "booking_reference": "BK1", "booking_status": status,
               "price_breakdown": breakdown, "tee_date": tee_date or _club_now().date()}

    async def select(sql, params):
        return [{"balance": wallet_balance}] if "FROM wallets" in sql else [booking]

    mock_db.select = AsyncMock(side_effect=select)
    service.repository.get_data = AsyncMock(return_value={"data": [{"id": "ptype"}]})
    service.repository.update_data = AsyncMock()
    service.payment_manager.pay_from_wallet = AsyncMock(
        return_value={"payment_id": "pay-9", "payment_reference": "WALLET_X"}
    )
    service.notification_service.publish_user_notification = AsyncMock()
    return service


async def test_member_priced_seats_lists_named_member_co_players_only():
    from src.modules.tee_time.service import TeeTimeService
    seats = TeeTimeService.member_priced_seats(_member_breakdown(), {"m2": "Ola Bello"})
    assert seats == [{
        "position": 2, "account_id": "m2", "member_name": "Ola Bello",
        "member_price": 3000.0, "non_member_price": 13000.0, "difference": 10000.0,
        "difference_collected": False, "collection": None,
    }]
    assert TeeTimeService.member_priced_seats(json.dumps(_member_breakdown()))[0]["position"] == 2
    assert TeeTimeService.member_priced_seats(None) == []


async def test_starter_bookings_carry_member_priced_seats_with_names(mock_db):
    service = _svc(mock_db)
    row = {**_check_in_row(), "price_breakdown": _member_breakdown(), "account_id": "booker"}
    mock_db.select = AsyncMock(side_effect=[[row], [{"id": "m2", "first_name": "Ola", "last_name": "Bello"}]])
    with _rules_patch():
        result = await service.get_starter_bookings()
    assert result[0]["member_priced_seats"][0]["member_name"] == "Ola Bello"
    assert mock_db.select.await_args_list[1].args[1] == (["m2"],)


async def test_starter_bookings_report_the_check_in_window_for_each_tee_time(mock_db):
    from src.utils.serializer import serialize_response

    service = _svc(mock_db)
    mock_db.select = AsyncMock(return_value=[
        _check_in_row(id="ready", tee_time=time(9)),
        _check_in_row(id="early", tee_time=time(11)),
        _check_in_row(id="closed", tee_time=time(7)),
        _check_in_row(id="future", tee_date=date(2026, 10, 11)),
        _check_in_row(id="cancelled", tee_time_is_cancelled=True),
    ])
    rules = {"check_in_opens_minutes_before": 60, "check_in_closes_minutes_after": 30}
    service._booking_rules = AsyncMock(return_value=rules)
    with _at(datetime(2026, 10, 10, 8)):
        bookings = {booking["id"]: booking for booking in await service.get_starter_bookings()}

    service._booking_rules.assert_awaited_once()
    ready = serialize_response(bookings["ready"])
    early = serialize_response(bookings["early"])
    assert ready["is_check_in_window_open"] is True
    assert "check_in_window_error" not in ready
    assert early["is_check_in_window_open"] is False
    assert early["check_in_window_error"].startswith("Check-in opens at 10:00")
    assert bookings["closed"]["check_in_window_error"].startswith("Check-in closed at 07:30")
    assert bookings["future"]["check_in_window_error"].startswith("Check-in is only allowed on the tee date")
    assert bookings["cancelled"]["tee_time_is_cancelled"] is True
    assert "tt.is_cancelled AS tee_time_is_cancelled" in mock_db.select.await_args_list[0].args[0]


async def test_starter_bookings_filters_the_selected_day_in_the_database(mock_db):
    service = _svc(mock_db)
    mock_db.select = AsyncMock(return_value=[])
    assert await service.get_starter_bookings(tee_date="2026-10-10") == []
    query, params = mock_db.select.await_args.args
    assert "WHERE tt.tee_date = $1" in query
    assert params == (date(2026, 10, 10),)


async def test_collect_difference_charges_the_bookers_wallet_and_remarks_seat(mock_db):
    service = _collect_svc(mock_db, _member_breakdown())
    # An old client still sending a cash method is charged to the wallet too.
    result = await service.starter_collect_member_difference("b1", 2, "starter-1", method="Cash", note="no-show")

    kwargs = service.payment_manager.pay_from_wallet.await_args.kwargs
    assert kwargs["amount"] == 10000.0 and kwargs["payment_type_id"] == "ptype"
    assert kwargs["account_id"] == "booker" and kwargs["refund_on_failure"] is False
    assert kwargs["metadata"]["booking_id"] == "b1" and kwargs["metadata"]["seat_position"] == 2
    assert kwargs["metadata"]["member_account_id"] == "m2" and kwargs["metadata"]["collected_by"] == "starter-1"
    mock_db.transaction.assert_called()

    saved = service.repository.update_data.await_args.args
    assert saved[0] == "tee_time_bookings" and saved[1] == "b1"
    seat = saved[2]["price_breakdown"]["seats"][1]
    assert seat["price_tier"] == "non_member" and seat["price"] == 13000.0 and seat["is_member"] is False
    assert seat["member_difference"]["payment_id"] == "pay-9"
    assert seat["member_difference"]["collected_by"] == "starter-1"
    assert seat["member_difference"]["method"] == "wallet"
    assert service.notification_service.publish_user_notification.await_args.kwargs["user_id"] == "booker"
    assert saved[2]["price_breakdown"]["member_seats"] == 1
    assert saved[2]["price_breakdown"]["collected_differences_total"] == 10000.0
    assert result["amount"] == 10000.0
    assert result["member_priced_seats"][0]["difference_collected"] is True


async def test_collect_difference_refused_twice_and_for_wrong_seats(mock_db):
    collected = _member_breakdown(member_difference={"amount": 10000.0}, price_tier="non_member")
    service = _collect_svc(mock_db, collected)
    with pytest.raises(HTTPException) as exc_info:
        await service.starter_collect_member_difference("b1", 2, "s1")
    assert exc_info.value.status_code == 409

    service = _collect_svc(mock_db, _member_breakdown())
    for position in (1, 3):  # booker's own seat, guest seat
        with pytest.raises(HTTPException) as exc_info:
            await service.starter_collect_member_difference("b1", position, "s1")
        assert exc_info.value.status_code == 400
    with pytest.raises(HTTPException) as exc_info:
        await service.starter_collect_member_difference("b1", 9, "s1")
    assert exc_info.value.status_code == 404
    service.payment_manager.pay_from_wallet.assert_not_awaited()
    service.repository.update_data.assert_not_awaited()


async def test_collect_difference_needs_enough_in_the_bookers_wallet(mock_db):
    service = _collect_svc(mock_db, _member_breakdown(), wallet_balance=4000)
    with pytest.raises(HTTPException) as exc_info:
        await service.starter_collect_member_difference("b1", 2, "s1")
    assert exc_info.value.status_code == 400
    assert "top up" in str(exc_info.value.detail) and "4,000" in str(exc_info.value.detail)
    service.payment_manager.pay_from_wallet.assert_not_awaited()
    service.repository.update_data.assert_not_awaited()


async def test_collect_difference_needs_confirmed_booking(mock_db):
    service = _collect_svc(mock_db, _member_breakdown(), status="pending")
    with pytest.raises(HTTPException) as exc_info:
        await service.starter_collect_member_difference("b1", 2, "s1")
    assert exc_info.value.status_code == 400
    service.payment_manager.pay_from_wallet.assert_not_awaited()


# -- releasing an abandoned checkout ------------------------------------------

async def test_release_unpaid_hold_cancels_like_an_expiry(mock_db):
    service = _svc(mock_db)
    service.db.select = AsyncMock(return_value=[{"id": "b1", "account_id": "a1", "booking_status": "pending", "payment_id": "p1"}])
    service.confirm_payment_and_booking = AsyncMock(return_value={"status": "abandoned", "booking": {"booking_status": "pending"}})
    service.cancel_tee_time_booking = AsyncMock(return_value=True)
    result = await service.release_unpaid_hold("b1", "a1")
    assert result == {"released": True, "booking_status": "cancelled"}
    kwargs = service.cancel_tee_time_booking.await_args.kwargs
    assert kwargs["only_if_pending"] is True
    # Treated as an expiry so a payment that still lands reinstates the booking.
    assert kwargs["cancellation_source"] == "payment_expiry"


async def test_release_unpaid_hold_confirms_when_the_payment_went_through(mock_db):
    service = _svc(mock_db)
    service.db.select = AsyncMock(return_value=[{"id": "b1", "account_id": "a1", "booking_status": "pending", "payment_id": "p1"}])
    service.confirm_payment_and_booking = AsyncMock(return_value={"status": "success", "booking": {"booking_status": "confirmed"}})
    service.cancel_tee_time_booking = AsyncMock(return_value=True)
    result = await service.release_unpaid_hold("b1", "a1")
    assert result == {"released": False, "booking_status": "confirmed"}
    service.cancel_tee_time_booking.assert_not_awaited()


async def test_release_unpaid_hold_only_for_the_golfers_own_pending_booking(mock_db):
    from oguild.response import Error as OguildError

    service = _svc(mock_db)
    service.cancel_tee_time_booking = AsyncMock(return_value=True)
    service.db.select = AsyncMock(return_value=[{"id": "b1", "account_id": "someone-else", "booking_status": "pending", "payment_id": None}])
    with pytest.raises(Exception) as exc_info:
        await service.release_unpaid_hold("b1", "a1")
    assert "not found" in str(exc_info.value).lower()
    service.db.select = AsyncMock(return_value=[{"id": "b1", "account_id": "a1", "booking_status": "confirmed", "payment_id": "p1"}])
    assert await service.release_unpaid_hold("b1", "a1") == {"released": False, "booking_status": "confirmed"}
    service.cancel_tee_time_booking.assert_not_awaited()


async def test_lapsed_hold_sweep_is_throttled(mock_db):
    import src.modules.tee_time.service as tt

    service = _svc(mock_db)
    service.cleanup_expired_bookings = AsyncMock(return_value={})
    tt._last_lapsed_hold_sweep = 0.0
    await service.release_lapsed_holds_soon()
    await service.release_lapsed_holds_soon()
    assert service.cleanup_expired_bookings.await_count == 1
    assert tt.PAYMENT_HOLD_MINUTES == 2


@pytest.mark.parametrize(
    "now, window, blocked",
    [
        (datetime(2026, 10, 10, 7, 59), 2, True),   # 48h + 1 min before 08:00 Mon
        (datetime(2026, 10, 10, 8, 0), 2, False),   # exactly 48h before
        (datetime(2026, 10, 1, 8, 0), 0, False),    # 0 = no limit
        (datetime(2026, 10, 1, 8, 0), None, False),  # key missing = no limit
    ],
)
async def test_tee_time_opens_for_booking_window_days_before(mock_db, now, window, blocked):
    service = TeeTimeManager(mock_db).service
    row = {"tee_date": date(2026, 10, 12), "tee_time": "08:00"}
    with patch(
        "src.services.settings_service.settings_service.get_booking_settings",
        new_callable=AsyncMock,
        return_value={} if window is None else {"booking_window_days": window},
    ), patch("src.modules.tee_time.service._club_now", return_value=now):
        if blocked:
            with pytest.raises(HTTPException) as exc:
                await service._ensure_booking_open(row)
            assert exc.value.status_code == 400
            assert "Sat 10 Oct at 08:00" in str(exc.value.detail)
        else:
            await service._ensure_booking_open(row)


async def test_book_tee_time_refuses_a_day_not_open_yet(mock_db, sample_account_id):
    manager = TeeTimeManager(mock_db)
    mock_db.transaction = Mock(
        return_value=AsyncMock(__aenter__=AsyncMock(return_value=None), __aexit__=AsyncMock(return_value=None))
    )
    manager.service.repository.get_data = AsyncMock(return_value={"email": "a@b.c", "email_verified": True})
    manager.service.repository.get_tee_time_for_update = AsyncMock(
        return_value={"id": "tt1", "tee_date": date(2030, 1, 3), "tee_time": "08:00", "is_available": True, "is_cancelled": False}
    )
    manager.service.repository.atomic_reserve_slots = AsyncMock()
    with patch(
        "src.services.settings_service.settings_service.get_booking_settings",
        new_callable=AsyncMock,
        return_value={"booking_window_days": 2, "max_players_per_tee_time": 4},
    ), patch("src.utils.email_gate.require_verified_email", return_value="a@b.c"):
        with pytest.raises(HTTPException) as exc:
            await manager.service.book_tee_time({"tee_time_id": "tt1", "account_id": sample_account_id, "players_count": 1})
    assert "opens for booking on" in str(exc.value.detail)
    manager.service.repository.atomic_reserve_slots.assert_not_called()


def _walk_in_service(mock_db, balance):
    manager = TeeTimeManager(_tx_db(mock_db))
    service = manager.service
    service._resolve_starter_booking_account = AsyncMock(return_value={"id": "a1", "first_name": "Ada", "last_name": "Obi"})
    service.repository.get_data = AsyncMock(return_value={"id": "tt1"})
    service.repository.get_tee_time_for_update = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2026, 10, 15), "tee_time": time(9, 0),
        "is_available": True, "is_cancelled": False, "current_players": 0, "max_players": 4,
    })
    service.repository.atomic_reserve_slots = AsyncMock(return_value=True)
    service.repository.release_slots = AsyncMock()
    service.repository.count_active_bookings_for_account_on_date = AsyncMock(return_value=0)
    service.repository.lock_accounts_for_tee_date = AsyncMock()
    service.repository.find_accounts_already_in_tee_time = AsyncMock(return_value=[])
    service._ensure_course_open = AsyncMock()
    service.compute_seat_pricing = AsyncMock(return_value={
        "_total_decimal": Decimal("2000.00"), "_per_player_decimal": Decimal("2000.00"), "total": 2000.0,
    })
    service._tee_time_payment_type_id = AsyncMock(return_value="ptype")
    service.payment_manager.pay_from_wallet = AsyncMock(return_value={"payment_id": "pay-1", "payment_reference": "W1"})
    service.repository.create_data = AsyncMock(return_value={"id": "b1"})
    service.confirm_payment_and_booking = AsyncMock()

    async def select(sql, params):
        if "FROM wallets" in sql:
            return [{"balance": balance}]
        return [{"id": "b1", "booking_status": "confirmed"}]

    mock_db.select = AsyncMock(side_effect=select)
    return manager, service


async def test_walk_in_is_paid_from_the_golfers_wallet(mock_db):
    manager, service = _walk_in_service(mock_db, balance=5000)
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 15, 7, 0)):
        result = await manager.starter_book_tee_time("tt1", {"account_id": "a1", "method": "cash"}, created_by="s1")
    kwargs = service.payment_manager.pay_from_wallet.await_args.kwargs
    assert kwargs["account_id"] == "a1" and kwargs["amount"] == 2000.0 and kwargs["refund_on_failure"] is False
    booking = service.repository.create_data.await_args.args[1]
    assert booking["booking_status"] == "confirmed" and booking["payment_id"] == "pay-1"
    assert result["paid_from_wallet"] is True
    service.repository.release_slots.assert_not_awaited()


async def test_walk_in_without_enough_in_the_wallet_is_refused_and_frees_the_seats(mock_db):
    from fastapi import HTTPException
    manager, service = _walk_in_service(mock_db, balance=500)
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 15, 7, 0)):
        with pytest.raises(HTTPException) as exc_info:
            await manager.starter_book_tee_time("tt1", {"account_id": "a1"}, created_by="s1")
    assert exc_info.value.status_code == 400 and "top up" in str(exc_info.value.detail)
    service.payment_manager.pay_from_wallet.assert_not_awaited()
    service.repository.create_data.assert_not_awaited()
    service.repository.release_slots.assert_awaited_once_with("tt1", 1)


async def test_booking_closes_at_daily_cutoff(mock_db):
    """Saturday cut-off 11:50: golfers can book at 11:49, not at 11:50."""
    from fastapi import HTTPException
    from src.modules.tee_time.service import TeeTimeService

    service = TeeTimeService(mock_db)
    row = {"tee_date": date(2026, 10, 17), "tee_time": "14:00:00"}  # a Saturday
    day_pricing = {"saturday": {"booking_closes_at": "11:50"}}
    with patch("src.modules.tee_time.service.settings_service.get_tee_time_day_pricing", AsyncMock(return_value=day_pricing)), \
         patch("src.modules.tee_time.service.settings_service.get_booking_settings", AsyncMock(return_value={})):
        with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 17, 11, 49)):
            await service._ensure_booking_open(row)
        with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 17, 11, 50)):
            with pytest.raises(HTTPException) as exc:
                await service._ensure_booking_open(row)
    assert "closed at 11:50" in str(exc.value.detail)


async def test_no_cutoff_when_not_set(mock_db):
    from src.modules.tee_time.service import TeeTimeService

    service = TeeTimeService(mock_db)
    row = {"tee_date": date(2026, 10, 17), "tee_time": "14:00:00"}
    with patch("src.modules.tee_time.service.settings_service.get_tee_time_day_pricing", AsyncMock(return_value={"saturday": {"booking_closes_at": ""}})), \
         patch("src.modules.tee_time.service.settings_service.get_booking_settings", AsyncMock(return_value={})), \
         patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 17, 13, 0)):
        await service._ensure_booking_open(row)


def test_booking_closes_at_setting_is_validated():
    from src.services.settings_service import SettingsValidationError, _coerce_day_pricing

    assert _coerce_day_pricing("saturday", {"booking_closes_at": "11:50"})["booking_closes_at"] == "11:50"
    assert _coerce_day_pricing("saturday", {"booking_closes_at": ""})["booking_closes_at"] == ""
    with pytest.raises(SettingsValidationError):
        _coerce_day_pricing("saturday", {"booking_closes_at": "25:00"})


async def test_walk_in_rejected_when_golfer_already_booked_that_day(mock_db):
    from fastapi import HTTPException
    manager, service = _walk_in_service(mock_db, balance=5000)
    service.repository.find_accounts_already_in_tee_time = AsyncMock(
        return_value=[{"id": "a1", "first_name": "Ada", "last_name": "Obi"}]
    )
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 15, 7, 0)):
        with pytest.raises(HTTPException) as exc_info:
            await manager.starter_book_tee_time("tt1", {"account_id": "a1"}, created_by="s1")
    assert exc_info.value.status_code == 409 and "Ada Obi" in str(exc_info.value.detail)
    service.repository.lock_accounts_for_tee_date.assert_awaited_once_with(["a1"], "tt1")
    service.payment_manager.pay_from_wallet.assert_not_awaited()
    service.repository.release_slots.assert_awaited_once_with("tt1", 1)


async def test_already_booked_lookup_covers_the_whole_tee_date(mock_db):
    from src.modules.tee_time.repository import TeeTimeRepository
    mock_db.select = AsyncMock(return_value=[])
    await TeeTimeRepository(mock_db).find_accounts_already_in_tee_time("tt1", ["a1"])
    sql = mock_db.select.call_args[0][0]
    assert "t.tee_date = (SELECT tee_date FROM tee_times WHERE id = $1)" in sql


async def test_added_players_are_notified_but_not_the_booker(mock_db):
    service = _svc(mock_db)
    booking = [{
        "account_id": "booker", "tee_date": date(2026, 10, 18), "tee_time": time(7, 30),
        "first_name": "Ada", "last_name": "Obi",
    }]
    # booking row, then the account lookups for the two guest emails
    mock_db.select = AsyncMock(side_effect=[booking, [], [{"id": "m3"}]])
    service.get_booking_players = AsyncMock(return_value=[
        {"account_id": "booker"}, {"account_id": "m2"}, {"account_id": None, "guest_email": "g@x.com", "guest_name": "Gus"},
        {"account_id": None, "guest_email": "Member@Club.ng", "guest_name": "Mo"},
        {"account_id": None, "guest_email": None},
    ])
    service.notification_service.publish_user_notification = AsyncMock()
    with patch("src.modules.tee_time.service.sender.send_notification_email", AsyncMock()) as email:
        await service.notify_booking_players("bk1")
    calls = [c.kwargs for c in service.notification_service.publish_user_notification.await_args_list]
    assert [c["user_id"] for c in calls] == ["m2", "m3"]
    assert all(c["send_email"] and c["force_in_app"] for c in calls)
    assert "Ada Obi booked you on Sun 18 Oct at 07:30" in calls[0]["message"]
    assert email.await_count == 1 and email.await_args.kwargs["recipient_email"] == "g@x.com"


async def test_flight_players_are_deduplicated_and_renumbered(mock_db):
    service = _svc(mock_db)
    mock_db.select = AsyncMock(return_value=[
        {"account_id": "a1", "first_name": "Ada", "created_at": 1, "position": 1},
        {"account_id": None, "guest_name": "Gus", "guest_email": None, "created_at": 1, "position": 2},
        {"account_id": "a1", "first_name": "Ada", "created_at": 1, "position": 0},
        {"account_id": "b1", "first_name": "Bo", "created_at": 2, "position": 0},
    ])
    players = await service.get_flight_players("bk1")
    assert [(p.get("account_id"), p["position"]) for p in players] == [("a1", 1), (None, 2), ("b1", 3)]


async def test_slot_flight_keeps_registered_nonmembers_out_of_member_badge(mock_db):
    service = _svc(mock_db)
    mock_db.select = AsyncMock(return_value=[
        {"account_id": "a1", "first_name": "Ada", "membership_number": "OLD-17", "is_member": False},
        {"account_id": "a1", "first_name": "Ada", "membership_number": "OLD-17", "is_member": False},
        {"account_id": "a2", "first_name": "Ben", "membership_number": "CURRENT-23", "is_member": True},
        {"account_id": None, "guest_name": "Grace", "is_member": False},
    ])

    rows = await service.get_slot_flight("slot-1")

    assert [(p["name"], p["account_id"], p["is_member"], p["is_guest"], p["membership_number"]) for p in rows] == [
        ("Ada", "a1", False, True, None),
        ("Ben", "a2", True, False, "CURRENT-23"),
        ("Grace", None, False, True, None),
    ]
    sql, params = mock_db.select.await_args.args
    assert "am.account_id = players.account_id" in sql
    assert "am.start_date <= $2::date AND am.end_date >= $2::date" in sql
    assert params[0] == "slot-1"


def test_walk_in_may_book_a_slot_that_just_went_off():
    from src.modules.tee_time.service import TeeTimeService
    service = TeeTimeService(Mock())
    row = {"tee_date": date(2026, 10, 19), "tee_time": time(8, 0)}
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 19, 8, 40)):
        with pytest.raises(HTTPException):
            service._ensure_tee_time_not_past(row)  # golfers in the app
        service._ensure_tee_time_not_past(row, grace_minutes=service.WALK_IN_GRACE_MINUTES)  # desk
    with patch("src.modules.tee_time.service._club_now", return_value=datetime(2026, 10, 19, 9, 5)):
        with pytest.raises(HTTPException):
            service._ensure_tee_time_not_past(row, grace_minutes=service.WALK_IN_GRACE_MINUTES)



async def test_already_booked_lookup_ignores_the_bookers_own_unpaid_attempts(mock_db):
    from src.modules.tee_time.repository import TeeTimeRepository
    mock_db.select = AsyncMock(return_value=[])
    await TeeTimeRepository(mock_db).find_accounts_already_in_tee_time("tt1", ["a1"], "a1")
    sql, params = mock_db.select.call_args[0]
    assert "b.booking_status = 'pending' AND b.account_id::text = COALESCE($3, '')" in sql
    assert params == ("tt1", ["a1"], "a1")


def test_time_slots_morning_afternoon_evening():
    from datetime import time as t
    from src.modules.tee_time.service import TeeTimeService
    derive = TeeTimeService._derive_time_slot
    assert derive(t(5, 30)) == "morning" and derive(t(11, 50)) == "morning"
    assert derive(t(12, 0)) == "afternoon" and derive(t(15, 50)) == "afternoon"
    assert derive(t(16, 0)) == "evening" and derive(t(17, 30)) == "evening"


async def test_collect_difference_refused_after_the_tee_date(mock_db):
    from src.modules.tee_time.service import _club_now
    service = _collect_svc(mock_db, _member_breakdown(), tee_date=_club_now().date() - timedelta(days=6))
    with pytest.raises(HTTPException) as exc_info:
        await service.starter_collect_member_difference("b1", 2, "s1")
    assert exc_info.value.status_code == 400
    service.payment_manager.pay_from_wallet.assert_not_called()


async def test_member_rate_covers_lapsed_members_only_until_the_deadline(mock_db):
    from src.modules.tee_time.repository import TeeTimeRepository

    repo = TeeTimeRepository(mock_db)
    settings = {"deadline": "2027-01-31"}
    with patch("src.modules.membership.active.is_active_member", AsyncMock(return_value=False)), \
         patch("src.modules.membership.renewal_settings.get_renewal_settings", AsyncMock(return_value=settings)):
        # Before the deadline: last year's member keeps the member rate.
        with patch("src.modules.membership.active.club_today", return_value=date(2027, 1, 20)):
            mock_db.select = AsyncMock(return_value=[{"?column?": 1}])
            assert await repo.check_active_membership("a1", date(2027, 2, 10))
            query, params = mock_db.select.call_args.args
            assert "'new', 'paid', 'expired'" in query and params == ("a1", [2026])
        # Late 2026: people lapsed in 2025 keep their earlier one-year grace until it ends.
        with patch("src.modules.membership.active.club_today", return_value=date(2026, 11, 20)):
            mock_db.select = AsyncMock(return_value=[{"?column?": 1}])
            assert await repo.check_active_membership("a1", date(2026, 12, 1))
            assert mock_db.select.call_args.args[1] == ("a1", [2025, 2026])
            mock_db.select = AsyncMock(return_value=[])
            assert not await repo.check_active_membership("a1", date(2027, 2, 10))  # was never a member
        # After the deadline: non-member rate, and no lookup needed.
        with patch("src.modules.membership.active.club_today", return_value=date(2027, 2, 1)):
            mock_db.select = AsyncMock(return_value=[{"?column?": 1}])
            assert not await repo.check_active_membership("a1", date(2027, 2, 10))
            mock_db.select.assert_not_called()

    with patch("src.modules.membership.active.is_active_member", AsyncMock(return_value=True)):
        mock_db.select = AsyncMock()
        assert await repo.check_active_membership("a1", date(2027, 6, 1))  # paid up: always member rate
        mock_db.select.assert_not_called()


async def test_booking_rate_for_reports_override_then_membership(mock_db):
    from src.modules.tee_time.service import TeeTimeService

    service = TeeTimeService(mock_db)
    service._tee_time_override_for = AsyncMock(return_value=Decimal("5000"))
    assert await service.booking_rate_for("a1") == {"tier": "override", "price": 5000.0}

    service._tee_time_override_for = AsyncMock(return_value=None)
    service.repository.check_active_membership = AsyncMock(return_value=True)
    assert await service.booking_rate_for("a1") == {"tier": "member", "price": None}
    service.repository.check_active_membership = AsyncMock(return_value=False)
    assert await service.booking_rate_for("a1") == {"tier": "non_member", "price": None}


# --- owner identity: UUID (DB) vs string (JWT sub) -----------------------------

def test_same_account_matches_uuid_and_string():
    """A booking's account_id is a UUID from the DB; a token sub is a string.
    They must compare equal (the cancel/pay/QR 403 regression)."""
    import uuid
    from src.modules.tee_time.router import _same_account

    u = uuid.uuid4()
    assert _same_account(u, str(u)) is True
    assert _same_account(str(u), u) is True
    assert _same_account(u, str(uuid.uuid4())) is False
    assert _same_account(None, str(u)) is False
    assert _same_account(u, None) is False


async def test_cancel_booking_owner_uuid_not_forbidden(mock_db, mock_request):
    """Owner cancelling their own booking: account_id arrives as a UUID and the
    token sub as a string; the owner must be allowed through, not 403'd."""
    import uuid
    from src.modules.tee_time.router import cancel_booking

    owner = uuid.uuid4()
    mock_request.json = AsyncMock(return_value={})
    mock_request.state.current_user = {"sub": str(owner)}

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        inst = AsyncMock()
        inst.get_data = AsyncMock(return_value={"id": "b1", "account_id": owner})
        inst.cancel_booking_with_policy = AsyncMock(return_value={"cancelled": True})
        mock_mgr.return_value = inst

        result = await cancel_booking("b1", mock_request, mock_db)
        assert result is not None
        inst.cancel_booking_with_policy.assert_awaited_once()


async def test_cancel_booking_non_owner_forbidden(mock_db, mock_request):
    """A different golfer still can't cancel someone else's booking."""
    import uuid
    from src.modules.tee_time.router import cancel_booking

    mock_request.json = AsyncMock(return_value={})
    mock_request.state.current_user = {"sub": str(uuid.uuid4())}

    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        inst = AsyncMock()
        inst.get_data = AsyncMock(return_value={"id": "b1", "account_id": uuid.uuid4()})
        inst.cancel_booking_with_policy = AsyncMock(return_value={})
        mock_mgr.return_value = inst

        with pytest.raises((Error, HTTPException)):
            await cancel_booking("b1", mock_request, mock_db)
        inst.cancel_booking_with_policy.assert_not_awaited()


async def test_get_booking_rejects_non_owner(mock_db, mock_request):
    """A booking id alone must not expose someone else's booking (IDOR)."""
    import uuid
    from src.modules.tee_time.router import get_booking

    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": str(uuid.uuid4())}  # not the owner
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        inst = AsyncMock()
        inst.get_data = AsyncMock(return_value={"id": "b1", "account_id": uuid.uuid4()})
        mock_mgr.return_value = inst
        with pytest.raises((Error, HTTPException)):
            await get_booking("b1", mock_request, mock_db)


async def test_get_booking_allows_owner_uuid(mock_db, mock_request):
    """The owner (UUID account_id vs string sub) can read their own booking."""
    import uuid
    from src.modules.tee_time.router import get_booking

    owner = uuid.uuid4()
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": str(owner)}
    with patch("src.modules.tee_time.router.TeeTimeManager") as mock_mgr:
        inst = AsyncMock()
        inst.get_data = AsyncMock(return_value={"id": "b1", "account_id": owner})
        mock_mgr.return_value = inst
        result = await get_booking("b1", mock_request, mock_db)
        assert result is not None


async def test_public_availability_shape_and_bad_date(mock_db):
    from datetime import time as _t
    from src.modules.tee_time.service import TeeTimeService, _club_now
    svc = TeeTimeService(mock_db)
    today = _club_now().date()
    mock_db.select = AsyncMock(return_value=[
        {'tee_date': today, 'tee_time': _t(23, 59), 'current_players': 0, 'max_players': 4},
        {'tee_date': today, 'tee_time': _t(23, 58), 'current_players': 4, 'max_players': 4},
    ])
    summ = await svc.public_availability()
    assert summ['totalToday'] == 2
    assert summ['openToday'] == 1  # the full one is 'taken'
    assert isinstance(summ['days'], list) and summ['days'][0] == today.isoformat()
    # malformed date -> None so the route answers 400
    assert await svc.public_availability('nope') is None
    one = await svc.public_availability(today.isoformat())
    assert one['date'] == today.isoformat() and isinstance(one['slots'], list)


@pytest.mark.asyncio
async def test_ladies_thursday_payment_type(mock_db):
    """A women-only slot + a configured split -> the ladies payment type;
    a slot that is not women-only (e.g. open to all from noon) -> None
    (normal tee_time routing, wallet allowed)."""
    manager = TeeTimeManager(mock_db)
    svc = manager.service

    svc.db.select = AsyncMock(return_value=[{"id": "ladies-pt"}])
    assert await svc._ladies_thursday_payment_type_id({"women_only": True}) == "ladies-pt"
    # Not women-only (afternoon / any other day) -> normal routing.
    assert await svc._ladies_thursday_payment_type_id({"women_only": False}) is None
    assert await svc._ladies_thursday_payment_type_id({}) is None
    assert await svc._ladies_thursday_payment_type_id(None) is None

    # Women-only slot but no split set up yet -> normal routing.
    svc.db.select = AsyncMock(return_value=[])
    assert await svc._ladies_thursday_payment_type_id({"women_only": True}) is None


@pytest.mark.asyncio
async def test_starter_verifies_linked_paystack_booking_only(mock_db, mock_request):
    from uuid import UUID

    from src.modules.tee_time.router import starter_verify_booking_payment

    booking_id = UUID("11111111-1111-4111-8111-111111111111")
    mock_request.state.current_user = {"sub": "starter-id", "account_type": "starter"}
    mock_db.select.return_value = [{"reference": "PAY_BOOKING"}]

    with patch("src.modules.tee_time.router.Payment") as payment:
        payment.return_value.verify_payment = AsyncMock(return_value={"status": "pending"})
        response = await starter_verify_booking_payment(booking_id, mock_request, mock_db)
        payment.return_value.verify_payment.assert_awaited_once_with("PAY_BOOKING")
    assert b"pending" in response.body
    assert mock_db.select.await_args.args[1] == (booking_id,)


@pytest.mark.asyncio
async def test_golfer_cannot_use_starter_checkout_verification(mock_db, mock_request):
    from uuid import UUID

    from src.modules.tee_time.router import starter_verify_booking_payment

    mock_request.state.current_user = {"sub": "golfer-id", "account_type": "golfer"}
    with pytest.raises(HTTPException) as error:
        await starter_verify_booking_payment(UUID("11111111-1111-4111-8111-111111111111"), mock_request, mock_db)
    assert error.value.status_code == 403
    mock_db.select.assert_not_awaited()
