"""
Tests for account module (manager and router-level smoke where applicable).
"""
import pytest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock, patch
from oguild.response import Error

from src.modules.account.manager import AccountManager


pytestmark = pytest.mark.asyncio


def _attach_transaction_ctx(mock_db):
    @asynccontextmanager
    async def _transaction():
        yield

    mock_db.transaction = _transaction
    return mock_db

@pytest.fixture(autouse=True)
def mock_verify_record():
    with patch("src.core.manager.BaseManager._verify_record", new_callable=AsyncMock) as mock:
        yield mock

@pytest.fixture(autouse=True)
def mock_record_exists():
    with patch("src.core.manager.BaseManager.record_exists", new_callable=AsyncMock) as mock:
        mock.return_value = True
        yield mock



async def test_get_account_profile_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    
    # Mock repository methods
    manager.service.repository.get_account_basic_info = AsyncMock(return_value={
        "id": sample_account_id,
        "first_name": "John",
        "last_name": "Smith",
        "email": "john@example.com",
        "phone_number": "08030000000",
        "gender": None,
        "date_of_birth": None,
        "profile_image_url": None,
        "username": "johnsmith",
        "account_type": "golfer",
        "address": None,
        "is_active": True,
        "is_verified": True,
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
        "handicap": 0.0,
        "playing_hcp": 0.0,
        "club_id": None,
        "club_name": None,
        "membership_status_history": {},
    })
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=None)
    manager.service.repository.get_total_rounds_count = AsyncMock(return_value=5)
    manager.service.repository.get_total_connections_count = AsyncMock(return_value=3)
    manager.service.repository.get_account_statistics = AsyncMock(return_value={})

    result = await manager.get_account_profile(sample_account_id)
    assert result["id"] == sample_account_id
    assert result["phone_number"] == "08030000000"
    assert result["totalRounds"] == 5
    assert result["totalConnections"] == 3


async def test_get_account_profile_not_found(mock_db):
    manager = AccountManager(mock_db)
    mock_db.select = AsyncMock(return_value=[])
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.get_account_profile("missing")
    assert exc_info.value.status_code == 404


async def test_get_account_profile_handles_none_stats_values(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.service.repository.get_account_basic_info = AsyncMock(return_value={
        "id": sample_account_id,
        "first_name": "John",
        "last_name": "Smith",
        "email": "john@example.com",
        "gender": None,
        "date_of_birth": None,
        "profile_image_url": None,
        "username": "johnsmith",
        "account_type": "golfer",
        "address": None,
        "is_active": True,
        "is_verified": True,
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
        "handicap": None,
        "playing_hcp": None,
        "club_id": None,
        "club_name": None,
        "membership_status_history": {},
    })
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=None)
    manager.service.repository.get_total_rounds_count = AsyncMock(return_value=0)
    manager.service.repository.get_total_connections_count = AsyncMock(return_value=0)
    manager.service.repository.get_account_statistics = AsyncMock(return_value={
        "average_score": None,
        "best_score": None,
    })

    result = await manager.get_account_profile(sample_account_id)
    assert result["handicap"] == 0.0
    assert result["playingHcp"] == 0.0
    assert result["stats"]["average_score"] == 0.0
    assert result["stats"]["best_score"] == 0


async def test_update_account_profile_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.service.repository.update_account = AsyncMock(return_value=True)
    manager.service.repository.get_golfer_id = AsyncMock(return_value="g1")
    manager.service.repository.update_golfer = AsyncMock(return_value=True)
    
    # Mock get_account_profile since update calls it at the end
    manager.service.get_account_profile = AsyncMock(return_value={"id": sample_account_id, "first_name": "Jane"})

    result = await manager.update_account_profile(sample_account_id, {"first_name": "Jane", "handicap": 10.0})
    assert result is not None
    assert result["id"] == sample_account_id


async def test_update_account_profile_account_type_requires_admin(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.update_account_profile(
            sample_account_id, {"account_type": "starter"}
        )
    assert exc_info.value.status_code == 403


async def test_update_account_profile_account_type_invalid_value(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.update_account_profile(
            sample_account_id,
            {"account_type": "wizard"},
            allow_account_type_change=True,
        )
    assert exc_info.value.status_code == 400


async def test_update_account_profile_account_type_accepts_dev(mock_db, sample_account_id):
    # 'dev' is a real, seeded account_type in use (not a hypothetical) --
    # confirmed via a live DB query during the backend cleanup pass. It was
    # missing from ALLOWED_ACCOUNT_TYPES until that was caught; this guards
    # against re-dropping it. See tyb-platform/AUDIT.md B3.
    manager = AccountManager(mock_db)
    manager.service.repository.update_account = AsyncMock(return_value=True)
    manager.service.get_account_profile = AsyncMock(
        return_value={"id": sample_account_id, "account_type": "dev"}
    )

    result = await manager.update_account_profile(
        sample_account_id,
        {"account_type": "dev"},
        allow_account_type_change=True,
    )

    assert result["account_type"] == "dev"


async def test_update_account_profile_account_type_admin_allowed(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.service.repository.update_account = AsyncMock(return_value=True)
    manager.service.get_account_profile = AsyncMock(
        return_value={"id": sample_account_id, "account_type": "starter"}
    )

    result = await manager.update_account_profile(
        sample_account_id,
        {"account_type": "starter"},
        allow_account_type_change=True,
    )

    assert result["account_type"] == "starter"
    manager.service.repository.update_account.assert_awaited_once()
    called_account_id, called_data = manager.service.repository.update_account.call_args.args
    assert called_data["account_type"] == "starter"


async def test_create_account_staff_gets_golfer_profile(mock_db):
    _attach_transaction_ctx(mock_db)
    manager = AccountManager(mock_db)
    manager.service.get_account_by_email = AsyncMock(return_value=None)
    manager.service.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.repository.create_account = AsyncMock(return_value={"id": "acc-staff"})
    manager.service.repository.create_golfer = AsyncMock()
    manager.service.get_account = AsyncMock(
        return_value={
            "id": "acc-staff",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "account_type": "staff",
            "password_hash": "secret",
        }
    )

    result = await manager.create_account(
        {
            "first_name": "Ada",
            "last_name": "Lovelace",
            "email": "ada@example.com",
            "password": "Secret123!",
            "account_type": "staff",
        }
    )

    assert result["account"]["account_type"] == "staff"
    assert "password_hash" not in result["account"]
    assert result["created_golfer_profile"] is True  # staff also play, in the app
    manager.service.repository.create_golfer.assert_awaited_once()


async def test_create_account_marshal_gets_golfer_profile(mock_db):
    _attach_transaction_ctx(mock_db)
    manager = AccountManager(mock_db)
    manager.service.get_account_by_email = AsyncMock(return_value=None)
    manager.service.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.repository.create_account = AsyncMock(return_value={"id": "acc-marshal"})
    manager.service.repository.create_golfer = AsyncMock()
    manager.service.get_account = AsyncMock(
        return_value={
            "id": "acc-marshal",
            "first_name": "Marshal",
            "last_name": "Law",
            "account_type": "marshal",
            "password_hash": "secret",
        }
    )

    result = await manager.create_account(
        {
            "first_name": "Marshal",
            "last_name": "Law",
            "email": "marshal@example.com",
            "password": "Secret123!",
            "account_type": "marshal",
        }
    )

    assert result["account"]["account_type"] == "marshal"
    assert "password_hash" not in result["account"]
    assert result["created_golfer_profile"] is True  # staff also play, in the app
    manager.service.repository.create_golfer.assert_awaited_once()


async def test_create_account_golfer_creates_golfer_profile(mock_db):
    _attach_transaction_ctx(mock_db)
    manager = AccountManager(mock_db)
    manager.service.get_account_by_email = AsyncMock(return_value=None)
    manager.service.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.repository.create_account = AsyncMock(return_value={"id": "acc-golfer"})
    manager.service.repository.create_golfer = AsyncMock(return_value={"id": "g1"})
    manager.service.get_account = AsyncMock(
        return_value={
            "id": "acc-golfer",
            "first_name": "Tiger",
            "last_name": "Woods",
            "account_type": "golfer",
            "password_hash": "secret",
        }
    )

    result = await manager.create_account(
        {
            "first_name": "Tiger",
            "last_name": "Woods",
            "email": "tiger@example.com",
            "password": "Secret123!",
            "account_type": "golfer",
            "handicap": 1.2,
        }
    )

    assert result["account"]["account_type"] == "golfer"
    assert "password_hash" not in result["account"]
    assert result["created_golfer_profile"] is True
    manager.service.repository.create_golfer.assert_awaited_once()


async def test_create_account_rejects_invalid_account_type(mock_db):
    manager = AccountManager(mock_db)
    manager.service.get_account_by_email = AsyncMock(return_value=None)
    manager.service.get_account_by_phone = AsyncMock(return_value=None)
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.create_account(
            {
                "first_name": "Bad",
                "last_name": "Role",
                "email": "bad-role@example.com",
                "password": "Secret123!",
                "account_type": "wizard",
            }
        )
    assert exc_info.value.status_code == 400


async def test_create_guest_account_accepts_email_and_sends_welcome(mock_db):
    manager = AccountManager(mock_db)
    manager.service.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.create_data = AsyncMock(return_value={"id": "guest-1"})
    manager.service.repository.create_golfer = AsyncMock(return_value={"id": "golfer-1"})

    with patch("src.modules.account.service.email_sender") as mock_sender:
        mock_sender.send_starter_guest_welcome_email = AsyncMock(return_value=True)
        result = await manager.create_guest_account(
            {
                "first_name": "Guest",
                "last_name": "Player",
                "email": "guest@example.com",
                "send_welcome_email": True,
            }
        )

    assert result["id"] == "guest-1"
    manager.service.repository.create_data.assert_awaited_once()
    create_payload = manager.service.repository.create_data.await_args.args[1]
    assert create_payload["email"] == "guest@example.com"
    mock_sender.send_starter_guest_welcome_email.assert_awaited_once()


async def test_upload_profile_image_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from fastapi import UploadFile
    # Mock media service before importing router to avoid MinIO connection
    with patch("src.services.media.MediaService") as mock_media_class:
        mock_media_instance = Mock()
        mock_media_instance.save_uploads = AsyncMock(return_value=[{"file_url": "http://test.com/image.jpg"}])
        mock_media_class.return_value = mock_media_instance
        
        # Now import after mocking
        with patch("src.modules.account.router.media_service", mock_media_instance):
            from src.modules.account.router import upload_profile_image
            mock_file = Mock(spec=UploadFile)
            mock_file.filename = "x.jpg"
            mock_file.read = AsyncMock(return_value=b"data")
            mock_request.query_params = {"account_id": sample_account_id}
            mock_request.state.current_user = {"sub": sample_account_id}
            
            with patch("src.modules.account.router.AccountManager") as mock_mgr:
                mock_mgr.return_value.update_data = AsyncMock(return_value=True)
                result = await upload_profile_image(mock_request, [mock_file], None, None, mock_db)
                assert result is not None


async def test_get_membership_history(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    
    manager.service.repository.get_membership_history = AsyncMock(return_value=[
        {
            "id": "mem1", "membership_number": "MEM001", "status": "active", 
            "plan_id": "plan1", "plan_name": "Basic", "membership_type": "individual",
            "duration_months": 12, "base_price": 1000.0, "discount_percentage": 0.0,
            "final_price": 1000.0, "start_date": "2024-01-01", "end_date": "2024-12-31",
            "renewal_date": None, "auto_renewal": False, "form_url": None,
            "joined_date": "2024-01-01", "updated_at": "2024-01-01",
            "description": None, "benefits": None, "restrictions": None
        },
        {
            "id": "mem2", "membership_number": "MEM002", "status": "cancelled", 
            "plan_id": "plan2", "plan_name": "Premium", "membership_type": "individual",
            "duration_months": 12, "base_price": 2000.0, "discount_percentage": 0.0,
            "final_price": 2000.0, "start_date": "2023-01-01", "end_date": "2023-12-31",
            "renewal_date": None, "auto_renewal": False, "form_url": None,
            "joined_date": "2023-01-01", "updated_at": "2023-12-31",
            "description": None, "benefits": None, "restrictions": None
        }
    ])
    manager.service.repository.get_membership_history_count = AsyncMock(return_value=2)
    
    result = await manager.get_membership_history(sample_account_id)
    assert "memberships" in result
    assert "meta" in result



async def test_get_membership_history_with_filters(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    
    manager.service.repository.get_membership_history = AsyncMock(return_value=[{
        "id": "mem1", "membership_number": "MEM001", "status": "active", 
        "plan_id": "plan1", "plan_name": "Basic", "membership_type": "individual",
        "duration_months": 12, "base_price": 1000.0, "discount_percentage": 0.0,
        "final_price": 1000.0, "start_date": "2024-01-01", "end_date": "2024-12-31",
        "renewal_date": None, "auto_renewal": False, "form_url": None,
        "joined_date": "2024-01-01", "updated_at": "2024-01-01",
        "description": None, "benefits": None, "restrictions": None
    }])
    manager.service.repository.get_membership_history_count = AsyncMock(return_value=1)

    result = await manager.get_membership_history(sample_account_id, year=2024, limit=10, offset=0)
    assert "memberships" in result
    assert len(result["memberships"]) == 1


async def test_get_my_connections(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[
        {"id": "conn1", "friend_id": "friend1", "status": "accepted", "first_name": "John", "last_name": "Doe", "profile_image_url": None, "handicap": None, "username": "johndoe", "tybid": "T123", "playing_hcp": None}
    ])
    result = await manager.get_my_connections(sample_account_id)
    assert "connections" in result
    assert len(result["connections"]) > 0


async def test_get_account_statistics(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[{
        "account_id": sample_account_id,
        "total_rounds": 10,
        "average_score": 72.5,
        "best_score": 68,
        "worst_score": 85,
        "total_condors": 0,
        "total_albatrosses": 0,
        "total_eagles": 2,
        "total_birdies": 15,
        "total_pars": 30,
        "total_bogeys": 10,
        "total_double_bogeys": 3,
        "total_triple_bogeys": 0,
        "last_updated": "2024-01-01T00:00:00"
    }])
    result = await manager.get_account_statistics(sample_account_id)
    assert result["account_id"] == sample_account_id
    assert "total_rounds" in result


async def test_get_account_statistics_not_found(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[])
    result = await manager.get_account_statistics(sample_account_id)
    assert result["account_id"] == sample_account_id
    assert result["total_rounds"] == 0


async def test_add_connection_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    
    manager.service.repository.check_account_exists = AsyncMock(return_value=True)
    manager.service.repository.check_connection_exists = AsyncMock(return_value=None)
    manager.service.repository.get_account_name = AsyncMock(return_value="John Doe")
    manager.service.repository.create_connection_request = AsyncMock(return_value={"id": "conn1"})
    
    manager.service.notification_service = Mock()
    manager.service.notification_service.publish_user_notification = AsyncMock()

    result = await manager.add_connection(sample_account_id, "friend1")
    assert result["id"] == "conn1"


async def test_add_connection_self(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.add_connection(sample_account_id, sample_account_id)
    assert exc_info.value.status_code == 400


async def test_add_connection_friend_not_found(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException
    
    manager.service.repository.check_account_exists = AsyncMock(return_value=False)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.add_connection(sample_account_id, "missing")
    assert exc_info.value.status_code == 404


async def test_add_connection_already_connected(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException
    manager.record_exists = AsyncMock(return_value=True)
    manager.get_data = AsyncMock(return_value={"data": [{"status": "accepted"}]})
    with pytest.raises(HTTPException) as exc_info:
        await manager.add_connection(sample_account_id, "friend1")
    assert exc_info.value.status_code == 400


async def test_get_connection_requests(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[
        {"id": "req1", "account_id": "acc1", "friend_id": sample_account_id, "status": "pending", "created_at": "2024-01-01T00:00:00", "first_name": "John", "last_name": "Doe", "profile_image_url": None, "handicap": None, "username": "johndoe", "tybid": "T123", "playing_hcp": None}
    ])
    result = await manager.get_connection_requests(sample_account_id)
    assert "requests" in result


async def test_accept_connection_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    connection_data = {"id": "conn1", "friend_id": sample_account_id, "status": "pending", "account_id": "acc1"}
    
    manager.service.repository.get_connection_by_id = AsyncMock(return_value=connection_data)
    manager.service.repository.update_connection_status = AsyncMock(return_value=True)
    manager.service.repository.get_account_name = AsyncMock(return_value="John Doe")
    
    manager.service.notification_service = Mock()
    manager.service.notification_service.publish_user_notification = AsyncMock()

    result = await manager.accept_connection(sample_account_id, "conn1")
    assert result["message"] == "Connection accepted"


async def test_accept_connection_unauthorized(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException
    connection_data = {"id": "conn1", "friend_id": "other", "status": "pending"}
    manager.get_data = AsyncMock(return_value=connection_data)
    with pytest.raises(HTTPException) as exc_info:
        await manager.accept_connection("conn1", sample_account_id)
    assert exc_info.value.status_code == 403


async def test_decline_connection_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    connection_data = {"id": "conn1", "friend_id": sample_account_id, "status": "pending"}
    
    manager.service.repository.get_connection_by_id = AsyncMock(return_value=connection_data)
    manager.service.repository.update_connection_status = AsyncMock(return_value=True)
    
    result = await manager.decline_connection(sample_account_id, "conn1")
    assert result["message"] == "Connection declined"


async def test_remove_connection_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[{"id": "conn1"}])
    with patch.object(manager, "delete_data", return_value=True):
        result = await manager.remove_connection(sample_account_id, "friend1")
        assert "message" in result


async def test_remove_connection_not_found(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException
    manager.db.select = AsyncMock(return_value=[])
    with pytest.raises(HTTPException) as exc_info:
        await manager.remove_connection(sample_account_id, "friend1")
    assert exc_info.value.status_code == 404


async def test_get_round_invites(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[
        {"id": "inv1", "round_id": "round1", "status": "invited", "name": "Test Round", "created_at": "2024-01-01T00:00:00", "start_date": "2024-01-15", "start_time": "08:00:00", "hole_type": "full_18", "game_format": "stroke", "creator_first_name": "John", "creator_last_name": "Doe"}
    ])
    result = await manager.get_round_invites(sample_account_id)
    assert "invites" in result


async def test_get_my_rounds(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[
        {"id": "round1", "name": "Test Round", "type": "regular", "game_format": "stroke", "code": "RND001", "hole_type": "full_18", "hole_count": 18, "starting_hole": 1, "start_date": "2024-01-15", "start_time": "08:00:00", "end_date": None, "notes": None, "is_complete": False, "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"}
    ])
    result = await manager.get_my_rounds(sample_account_id)
    assert "rounds" in result


async def test_get_my_equipment(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.service.repository.get_my_equipment = AsyncMock(return_value=[{"id": "eq1", "name": "Driver", "account_id": sample_account_id, "is_active": True}])

    result = await manager.get_my_equipment(sample_account_id)
    assert len(result["equipment"]) >= 1
    assert result["equipment"][0]["id"] == "eq1"


async def test_get_my_bookings(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.db.select = AsyncMock(return_value=[
        {"id": "book1", "booking_reference": "REF001", "booking_status": "confirmed", "booking_date": "2024-01-15", "tee_date": "2024-01-15", "tee_time": "08:00:00", "players_count": 2, "total_price": 100.0, "price_per_player": 50.0, "time_slot": "08:00-09:00", "duration_minutes": 60, "special_requests": None, "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"}
    ])
    result = await manager.get_my_bookings(sample_account_id)
    assert "bookings" in result


async def test_get_account_gallery(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.service.repository.get_account_gallery = AsyncMock(return_value=[
        {"id": "gal1", "account_id": sample_account_id, "media_id": "media1", "file_url": "http://test.com/img1.jpg", "album_name": "Photos", "is_public": False, "is_active": True, "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00", "file_name": "img1.jpg", "alt_text": None, "caption": None, "media_type": "image", "file_size_bytes": 1024, "file_format": "jpg", "mime_type": "image/jpeg", "thumbnail_url": None},
        {"id": "gal2", "account_id": sample_account_id, "media_id": "media2", "file_url": "http://test.com/img2.jpg", "album_name": "Photos", "is_public": False, "is_active": True, "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00", "file_name": "img2.jpg", "alt_text": None, "caption": None, "media_type": "image", "file_size_bytes": 2048, "file_format": "jpg", "mime_type": "image/jpeg", "thumbnail_url": None}
    ])
    manager.service.repository.get_account_gallery_count = AsyncMock(return_value=2)

    filters = {"account_id": sample_account_id}
    result = await manager.get_account_gallery(filters)
    assert "data" in result
    assert "meta" in result


async def test_get_account_gallery_missing_account_id(mock_db):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.get_account_gallery({})
    assert exc_info.value.status_code == 400


async def test_set_gallery_image_as_profile_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    
    manager.service.repository.get_gallery_image = AsyncMock(return_value={"id": "media1", "file_url": "http://test.com/profile.jpg"})
    manager.service.repository.update_account = AsyncMock(return_value=True)
    manager.service.get_account_profile = AsyncMock(return_value={"id": sample_account_id, "profile_image_url": "http://test.com/profile.jpg"})
    
    result = await manager.set_gallery_image_as_profile(sample_account_id, "media1")
    assert result["id"] == sample_account_id


async def test_set_gallery_image_as_profile_not_found(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    from fastapi import HTTPException
    manager.db.select = AsyncMock(return_value=[])
    with pytest.raises(HTTPException) as exc_info:
        await manager.set_gallery_image_as_profile(sample_account_id, "missing")
    assert exc_info.value.status_code == 404


async def test_get_accounts_with_membership(mock_db):
    manager = AccountManager(mock_db)
    manager.service.repository.get_accounts_with_membership = AsyncMock(return_value=[
        {"id": "acc1", "first_name": "John", "last_name": "Doe", "is_active": True}
    ])
    manager.service.repository.get_accounts_with_membership_count = AsyncMock(return_value=1)

    filters = {"page": 1, "page_size": 10}
    result = await manager.get_accounts_with_membership(filters)
    assert "accounts" in result
    assert "meta" in result


# Router endpoint tests
async def test_upload_account_gallery_item_endpoint_smoke(mock_db, mock_request, sample_account_id):
    # Mock media service before importing
    with patch("src.services.media.MediaService") as mock_media_class:
        mock_media_instance = Mock()
        mock_media_instance.save_uploads = AsyncMock(return_value=[{"id": "media1", "file_url": "http://test.com/img.jpg"}])
        mock_media_class.return_value = mock_media_instance
        
        with patch("src.modules.account.router.media_service", mock_media_instance):
            from fastapi import UploadFile
            from src.modules.account.router import upload_account_gallery_item
            mock_file = Mock(spec=UploadFile)
            mock_file.filename = "img.jpg"
            mock_request.query_params = {"account_id": sample_account_id}
            mock_request.state.current_user = {"sub": sample_account_id}
            with patch("src.modules.account.router.AccountManager") as mock_mgr:
                mock_mgr.return_value.create_data = AsyncMock(return_value=[{"id": "gal1"}])
                result = await upload_account_gallery_item(mock_request, [mock_file], None, None, None, mock_db)
                assert result is not None


async def test_list_account_gallery_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import list_account_gallery
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_account_gallery = AsyncMock(return_value={"data": [], "meta": {}})
        result = await list_account_gallery(mock_request, mock_db)
        assert result is not None


async def test_list_other_users_gallery_shows_public_items_only(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import list_account_gallery
    mock_request.query_params = {"account_id": "someone-else"}
    mock_request.state.current_user = {"sub": sample_account_id, "account_type": "golfer"}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_account_gallery = AsyncMock(return_value={"data": [], "meta": {}})
        await list_account_gallery(mock_request, mock_db)
        filters = mock_mgr.return_value.get_account_gallery.await_args.kwargs["filters"]
        assert filters["is_public"] is True


async def test_set_gallery_image_as_profile_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import set_gallery_image_as_profile
    mock_request.json = AsyncMock(return_value={"media_id": "media1"})
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.set_gallery_image_as_profile = AsyncMock(return_value={"id": sample_account_id})
        result = await set_gallery_image_as_profile(mock_request, mock_db)
        assert result is not None


async def test_get_account_profile_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_account_profile
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_account_profile = AsyncMock(return_value={"id": sample_account_id})
        result = await get_account_profile(mock_request, mock_db)
        assert result is not None


async def test_update_account_profile_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import update_account_profile
    mock_request.json = AsyncMock(return_value={"first_name": "Jane"})
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.update_account_profile = AsyncMock(return_value={"id": sample_account_id})
        result = await update_account_profile(mock_request, mock_db)
        assert result is not None


async def test_create_account_endpoint_smoke(mock_db, mock_request):
    from src.modules.account.router import create_account
    mock_request.json = AsyncMock(
        return_value={
            "first_name": "Ada",
            "last_name": "Lovelace",
            "email": "ada@example.com",
            "password": "Secret123!",
            "account_type": "staff",
        }
    )
    mock_request.state.current_user = {"sub": "admin-1", "account_type": "admin"}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.create_account = AsyncMock(
            return_value={
                "account": {
                    "id": "acc-staff",
                    "first_name": "Ada",
                    "last_name": "Lovelace",
                    "account_type": "staff",
                },
                "created_golfer_profile": False,
            }
        )
        result = await create_account(mock_request, mock_db)
        assert result is not None


async def test_get_account_statistics_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_account_statistics
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_account_statistics = AsyncMock(return_value={"total_rounds": 10})
        result = await get_account_statistics(mock_request, mock_db)
        assert result is not None


async def test_get_connections_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_connections
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_my_connections = AsyncMock(return_value={"connections": []})
        result = await get_connections(mock_request, mock_db)
        assert result is not None


async def test_add_connection_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import add_connection
    mock_request.json = AsyncMock(return_value={"friend_id": "friend1"})
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.add_connection = AsyncMock(return_value={"id": "conn1"})
        result = await add_connection(mock_request, mock_db)
        assert result is not None


async def test_get_connection_requests_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_connection_requests
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_connection_requests = AsyncMock(return_value={"requests": []})
        result = await get_connection_requests(mock_request, mock_db)
        assert result is not None


async def test_accept_connection_request_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import accept_connection_request
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.accept_connection = AsyncMock(return_value={"status": "accepted"})
        result = await accept_connection_request("conn1", mock_request, mock_db)
        assert result is not None


async def test_decline_connection_request_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import decline_connection_request
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.decline_connection = AsyncMock(return_value={"status": "declined"})
        result = await decline_connection_request("conn1", mock_request, mock_db)
        assert result is not None


async def test_remove_connection_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import remove_connection
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.remove_connection = AsyncMock(return_value={"message": "Removed"})
        result = await remove_connection("friend1", mock_request, mock_db)
        assert result is not None


async def test_get_round_invites_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_round_invites
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_round_invites = AsyncMock(return_value={"invites": []})
        result = await get_round_invites(mock_request, mock_db)
        assert result is not None


async def test_get_rounds_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_rounds
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_my_rounds = AsyncMock(return_value={"rounds": []})
        result = await get_rounds(mock_request, mock_db)
        assert result is not None


async def test_get_equipment_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_equipment
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_my_equipment = AsyncMock(return_value={"equipment": []})
        result = await get_equipment(mock_request, mock_db)
        assert result is not None


async def test_get_my_bookings_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_my_bookings
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_my_bookings = AsyncMock(return_value={"bookings": []})
        result = await get_my_bookings(mock_request, mock_db)
        assert result is not None


async def test_get_accounts_endpoint_smoke(mock_db, mock_request):
    from src.modules.account.router import get_accounts
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": "admin-1", "account_type": "admin"}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_accounts_with_membership = AsyncMock(return_value={"accounts": [], "meta": {}})
        result = await get_accounts(mock_request, mock_db)
        assert result is not None


async def test_get_membership_history_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import get_membership_history
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.account.router.AccountManager") as mock_mgr:
        mock_mgr.return_value.get_membership_history = AsyncMock(return_value={"memberships": [], "meta": {}})
        result = await get_membership_history(mock_request, mock_db)
        assert result is not None


async def test_delete_account_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.account.router import delete_account
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_db.select = AsyncMock(side_effect=[[{"anonymized_at": None}], [{"keep": False}]])
    mock_db.commit = AsyncMock()
    result = await delete_account(mock_request, mock_db)
    assert result is not None
    sql = mock_db.commit.await_args.args[0]
    assert sql.startswith("DELETE FROM accounts")


async def test_delete_account_with_payments_is_anonymised_not_hard_deleted(mock_db, mock_request, sample_account_id):
    """A hard delete would hit payments_created_by_fkey (and lose money
    records); accounts with history are anonymised instead."""
    from src.modules.account.router import delete_account
    mock_request.query_params = {"account_id": sample_account_id}
    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_db.select = AsyncMock(side_effect=[[{"anonymized_at": None}], [{"keep": True}]])
    mock_db.commit = AsyncMock()
    with patch("src.modules.account_deletion.repository.AccountDeletionRepository.anonymise_account", new=AsyncMock(return_value=True)) as anon:
        await delete_account(mock_request, mock_db)
    anon.assert_awaited_once_with(sample_account_id)
    assert not any(c.args[0].startswith("DELETE FROM accounts") for c in mock_db.commit.await_args_list)
    assert "deletion_requested_at" in mock_db.commit.await_args_list[0].args[0]


async def test_add_equipment_success(mock_db, sample_account_id):
    manager = AccountManager(mock_db)
    manager.service.repository.add_equipment = AsyncMock(return_value={"id": "eq1", "name": "Driver"})
    
    result = await manager.add_equipment(sample_account_id, {"name": "Driver"})
    assert result["id"] == "eq1"
    assert result["name"] == "Driver"


# ---- Self-service profile edits & handicap change requests ---------------

from fastapi import HTTPException  # noqa: E402

ME = "550e8400-e29b-41d4-a716-446655440033"


def _svc(mock_db):
    manager = AccountManager(mock_db)
    svc = manager.service
    svc.get_account_profile = AsyncMock(return_value={"id": ME})
    svc.update_account_profile = AsyncMock(return_value={"id": ME, "updated": True})
    return svc


@pytest.mark.parametrize(
    "payload,status",
    [
        ({"handicap": 5}, 403),
        ({"account_type": "admin"}, 403),
        ({"email": "x@y.z"}, 403),
        ({"first_name": "  "}, 400),
        ({"username": "ab"}, 400),
        ({"username": "Has Space"}, 400),
        ({"phone_number": "call me"}, 400),
    ],
)
async def test_update_my_profile_rejects(mock_db, payload, status):
    svc = _svc(mock_db)
    svc.repository.username_taken = AsyncMock(return_value=False)
    with pytest.raises(HTTPException) as exc:
        await svc.update_my_profile(ME, payload)
    assert exc.value.status_code == status
    svc.update_account_profile.assert_not_called()


async def test_update_my_profile_username_taken_is_409(mock_db):
    svc = _svc(mock_db)
    svc.repository.username_taken = AsyncMock(return_value=True)
    with pytest.raises(HTTPException) as exc:
        await svc.update_my_profile(ME, {"username": "tiger.w"})
    assert exc.value.status_code == 409
    assert "@tiger.w is already taken" in str(exc.value.detail)


async def test_update_my_profile_normalises_and_saves(mock_db):
    svc = _svc(mock_db)
    svc.repository.username_taken = AsyncMock(return_value=False)
    result = await svc.update_my_profile(
        ME, {"first_name": " Ada ", "username": "@Ada_L", "middle_name": "ignored"}
    )
    assert result["updated"] is True
    svc.update_account_profile.assert_awaited_once_with(ME, {"first_name": "Ada", "username": "ada_l"})


@pytest.mark.parametrize("value", ["abc", None, 54.1, -10.5])
async def test_handicap_request_validates_range(mock_db, value):
    svc = _svc(mock_db)
    svc.repository.get_pending_handicap_request = AsyncMock(return_value=None)
    with pytest.raises(HTTPException) as exc:
        await svc.request_handicap_change(ME, value, None)
    assert exc.value.status_code == 400


async def test_handicap_request_one_pending_at_a_time(mock_db):
    svc = _svc(mock_db)
    svc.repository.get_pending_handicap_request = AsyncMock(return_value={"id": "r0"})
    svc.repository.create_handicap_request = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await svc.request_handicap_change(ME, 12.4, "Played 20 rounds")
    assert exc.value.status_code == 409
    svc.repository.create_handicap_request.assert_not_called()


async def test_handicap_request_created(mock_db):
    svc = _svc(mock_db)
    svc.repository.get_pending_handicap_request = AsyncMock(return_value=None)
    svc.repository.get_golfer_handicap = AsyncMock(return_value=18.0)
    svc.repository.create_handicap_request = AsyncMock(
        side_effect=lambda data: {**data, "id": "r1"}
    )
    result = await svc.request_handicap_change(ME, "12.44", " lessons ")
    assert result["requested_handicap"] == 12.4
    assert result["current_handicap"] == 18.0
    assert result["reason"] == "lessons"
    assert result["status"] == "pending"


async def test_approve_handicap_request_sets_handicap_and_notifies(mock_db):
    _attach_transaction_ctx(mock_db)
    svc = _svc(mock_db)
    svc.repository.get_handicap_request = AsyncMock(
        return_value={"id": "r1", "status": "pending", "account_id": ME}
    )
    svc.repository.review_handicap_request = AsyncMock(
        return_value={"id": "r1", "account_id": ME, "requested_handicap": 12.4, "status": "approved"}
    )
    svc._emit_scoreboard_refresh_for_profile_update = AsyncMock()
    mock_db.select = AsyncMock(return_value=[{"id": "g1"}])
    svc.notification_service.publish_user_notification = AsyncMock()
    result = await svc.review_handicap_request("r1", "admin-1", approve=True)
    assert result["status"] == "approved"
    query, params = mock_db.select.call_args.args
    # handicap AND playing_hcp written together in the same statement
    assert "INSERT INTO golfers" in query and "playing_hcp = EXCLUDED.playing_hcp" in query
    assert "handicap = EXCLUDED.handicap" in query
    assert params == (ME, 12.4)
    kwargs = svc.notification_service.publish_user_notification.call_args.kwargs
    assert kwargs["notification_type"] == "handicap_request_approved"
    assert kwargs["data"]["category"] == "account"


async def test_reject_handicap_request_needs_note_and_keeps_handicap(mock_db):
    _attach_transaction_ctx(mock_db)
    svc = _svc(mock_db)
    svc.repository.get_handicap_request = AsyncMock(
        return_value={"id": "r1", "status": "pending", "account_id": ME}
    )
    svc.repository.review_handicap_request = AsyncMock(
        return_value={"id": "r1", "account_id": ME, "requested_handicap": 2.0, "status": "rejected"}
    )
    mock_db.select = AsyncMock(return_value=[])
    svc.notification_service.publish_user_notification = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await svc.review_handicap_request("r1", "admin-1", approve=False, note=" ")
    assert exc.value.status_code == 400
    await svc.review_handicap_request("r1", "admin-1", approve=False, note="No card history")
    mock_db.select.assert_not_called()


async def test_reviewer_cannot_review_own_handicap_request(mock_db):
    _attach_transaction_ctx(mock_db)
    svc = _svc(mock_db)
    svc.repository.get_handicap_request = AsyncMock(
        return_value={"id": "r1", "status": "pending", "account_id": ME}
    )
    svc.repository.review_handicap_request = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await svc.review_handicap_request("r1", ME, approve=True)
    assert exc.value.status_code == 403
    svc.repository.review_handicap_request.assert_not_called()


async def test_review_already_reviewed_request_is_409(mock_db):
    svc = _svc(mock_db)
    svc.repository.get_handicap_request = AsyncMock(return_value={"id": "r1", "status": "approved"})
    with pytest.raises(HTTPException) as exc:
        await svc.review_handicap_request("r1", "admin-1", approve=True)
    assert exc.value.status_code == 409


# ------------------------------------------------- access control (audit fixes)

OTHER = "550e8400-e29b-41d4-a716-446655440044"


def _req(user, query=None, body=None):
    r = Mock()
    r.state = Mock()
    r.state.current_user = user
    r.query_params = query or {}
    r.json = AsyncMock(return_value=body or {})
    return r


@pytest.mark.parametrize(
    "route,manager_method",
    [
        ("get_account_statistics_by_path", "get_account_statistics"),
        ("get_connections_by_path", "get_my_connections"),
        ("get_rounds_by_path", "get_my_rounds"),
        ("get_equipment_by_path", "get_my_equipment"),
        ("get_my_bookings_by_path", "get_my_bookings"),
        ("get_membership_history_by_path", "get_membership_history"),
    ],
)
async def test_account_path_routes_are_self_or_staff(mock_db, route, manager_method):
    from src.modules.account import router as account_router

    fn = getattr(account_router, route)
    with patch("src.modules.account.router.AccountManager") as mgr:
        setattr(mgr.return_value, manager_method, AsyncMock(return_value={}))
        with pytest.raises(HTTPException) as exc:
            await fn(OTHER, _req({"sub": ME, "account_type": "golfer"}), mock_db)
        assert exc.value.status_code == 403
        # self and staff are allowed
        await fn(ME, _req({"sub": ME, "account_type": "golfer"}), mock_db)
        await fn(OTHER, _req({"sub": ME, "account_type": "staff"}), mock_db)


@pytest.mark.parametrize(
    "route,manager_method",
    [
        ("get_my_bookings", "get_my_bookings"),
        ("get_account_statistics", "get_account_statistics"),
        ("get_rounds", "get_my_rounds"),
        ("get_membership_history", "get_membership_history"),
    ],
)
async def test_account_query_param_routes_are_self_or_staff(mock_db, route, manager_method):
    from src.modules.account import router as account_router

    fn = getattr(account_router, route)
    with patch("src.modules.account.router.AccountManager") as mgr:
        setattr(mgr.return_value, manager_method, AsyncMock(return_value={}))
        with pytest.raises(HTTPException) as exc:
            await fn(_req({"sub": ME, "account_type": "golfer"}, {"account_id": OTHER}), mock_db)
        assert exc.value.status_code == 403
        await fn(_req({"sub": ME, "account_type": "admin"}, {"account_id": OTHER}), mock_db)


async def test_profile_hides_contact_details_from_other_members(mock_db):
    from src.modules.account.router import get_account_profile_by_path

    profile = {
        "id": OTHER, "first_name": "Ada", "email": "ada@x.com",
        "phone_number": "+234", "date_of_birth": "1990-01-01", "handicap": 9,
    }
    with patch("src.modules.account.router.AccountManager") as mgr:
        mgr.return_value.get_account_profile = AsyncMock(return_value=dict(profile))
        other = await get_account_profile_by_path(
            OTHER, _req({"sub": ME, "account_type": "golfer"}), mock_db
        )
        own = await get_account_profile_by_path(
            OTHER, _req({"sub": OTHER, "account_type": "golfer"}), mock_db
        )
    import json as _json
    other_body = _json.loads(other.body) if hasattr(other, "body") else other
    own_body = _json.loads(own.body) if hasattr(own, "body") else own
    other_text = _json.dumps(other_body)
    assert "ada@x.com" not in other_text and "+234" not in other_text
    assert "1990-01-01" not in other_text and "Ada" in other_text
    assert "ada@x.com" in _json.dumps(own_body)


async def test_invite_guest_is_scoped_to_caller(mock_db):
    from src.modules.account.router import invite_guest

    with patch("src.modules.account.router.AccountManager") as mgr:
        mgr.return_value.invite_guest = AsyncMock(return_value={"message": "ok"})
        await invite_guest(_req({"sub": ME, "account_type": "golfer"}, body={"email": "g@x.com"}), mock_db)
        mgr.return_value.invite_guest.assert_awaited_once_with("g@x.com", invited_by=ME)
        with pytest.raises(HTTPException) as exc:
            await invite_guest(_req({"sub": OTHER, "account_type": "guest"}, body={"email": "g@x.com"}), mock_db)
        assert exc.value.status_code == 403


async def test_invite_guest_daily_limit(mock_db):
    svc = AccountManager(mock_db).service
    mock_db.select = AsyncMock(return_value=[{"total": svc.GUEST_INVITES_PER_DAY}])
    with pytest.raises(HTTPException) as exc:
        await svc.invite_guest("g@x.com", invited_by=ME)
    assert exc.value.status_code == 429


async def test_register_device_token_unbinds_device_from_other_accounts(mock_db):
    svc = AccountManager(mock_db).service
    svc.repository.db.select = AsyncMock(return_value=[{"id": "s1"}])
    svc.repository.upsert_device_token = AsyncMock(return_value={"id": "dt1"})
    svc.repository.deactivate_device_tokens_of_other_accounts = AsyncMock(return_value=1)
    await svc.register_device_token(
        ME, "s1", {"installation_id": "inst-1", "push_token": "ExponentPushToken[x]", "platform": "ios"}
    )
    svc.repository.deactivate_device_tokens_of_other_accounts.assert_awaited_once_with(
        account_id=ME, installation_id="inst-1", push_token="ExponentPushToken[x]"
    )


async def test_deactivate_other_accounts_query_targets_same_device(mock_db):
    from src.modules.account.repository import AccountRepository

    mock_db.select = AsyncMock(return_value=[{"id": "x"}])
    n = await AccountRepository(mock_db).deactivate_device_tokens_of_other_accounts(ME, "inst-1", "tok")
    query, params = mock_db.select.call_args.args
    assert "account_id <> $1" in query and "is_active = false" in query
    assert "installation_id = $2 OR push_token = $3" in query
    assert params == (ME, "inst-1", "tok") and n == 1


async def test_membership_sync_wrong_otp_counts_attempt(mock_db):
    svc = AccountManager(mock_db).service
    mock_db.select = AsyncMock(side_effect=[[], [{"attempts": 1}]])
    with pytest.raises(HTTPException) as exc:
        await svc.verify_membership_sync_otp(ME, "TYB1", "000000")
    assert exc.value.status_code == 400
    update_query, params = mock_db.select.call_args.args
    assert "attempts = COALESCE(attempts, 0) + 1" in update_query
    assert params == (ME, svc.MEMBERSHIP_SYNC_MAX_OTP_ATTEMPTS)


async def test_membership_sync_burned_token_rejected(mock_db):
    from datetime import datetime, timedelta, timezone

    svc = AccountManager(mock_db).service
    mock_db.select = AsyncMock(return_value=[{
        "id": "t1", "attempts": 5, "is_used": True,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
        "metadata": {"tybid": "TYB1"},
    }])
    with pytest.raises(HTTPException) as exc:
        await svc.verify_membership_sync_otp(ME, "TYB1", "123456")
    assert "Too many" in str(exc.value.detail)


async def test_approved_handicap_request_is_stamped_request_approved(mock_db):
    _attach_transaction_ctx(mock_db)
    svc = _svc(mock_db)
    svc.repository.get_handicap_request = AsyncMock(
        return_value={"id": "r1", "status": "pending", "account_id": ME}
    )
    svc.repository.review_handicap_request = AsyncMock(
        return_value={"id": "r1", "account_id": ME, "requested_handicap": 9.8, "status": "approved"}
    )
    svc._emit_scoreboard_refresh_for_profile_update = AsyncMock()
    mock_db.select = AsyncMock(return_value=[{"id": "g1"}])
    svc.notification_service.publish_user_notification = AsyncMock()
    await svc.review_handicap_request("r1", "admin-1", approve=True)
    query, _ = mock_db.select.call_args.args
    # Same statement (inside the review transaction) as the handicap write.
    assert "handicap_confirmed_at = CURRENT_TIMESTAMP" in query
    assert "handicap_source = 'request_approved'" in query
    assert "'request_approved'" in query.split("VALUES")[1]


async def test_staff_profile_handicap_is_stamped_staff(mock_db):
    from datetime import datetime

    from src.modules.account.service import AccountService

    svc = AccountService(mock_db)
    svc.repository = Mock()
    svc.repository.update_account = AsyncMock()
    svc.repository.get_golfer_id = AsyncMock(return_value="g1")
    svc.repository.update_golfer = AsyncMock()
    svc._emit_scoreboard_refresh_for_profile_update = AsyncMock()
    svc.get_account_profile = AsyncMock(return_value={"id": ME})
    await svc.update_account_profile(ME, {"handicap": 11.2})
    golfer_id, data = svc.repository.update_golfer.await_args.args
    assert golfer_id == "g1"
    assert data["handicap"] == 11.2
    assert data["handicap_source"] == "staff"
    assert isinstance(data["handicap_confirmed_at"], datetime)


async def test_profile_update_without_handicap_leaves_source_alone(mock_db):
    from src.modules.account.service import AccountService

    svc = AccountService(mock_db)
    svc.repository = Mock()
    svc.repository.update_account = AsyncMock()
    svc.repository.get_golfer_id = AsyncMock(return_value="g1")
    svc.repository.update_golfer = AsyncMock()
    svc._emit_scoreboard_refresh_for_profile_update = AsyncMock()
    svc.get_account_profile = AsyncMock(return_value={"id": ME})
    await svc.update_account_profile(ME, {"first_name": "Ada", "club_id": "c1"})
    data = svc.repository.update_golfer.await_args.args[1]
    assert "handicap_source" not in data and "handicap_confirmed_at" not in data


@pytest.mark.parametrize("value,expected", [("female", "female"), (" Male ", "male")])
async def test_update_my_profile_accepts_gender(mock_db, value, expected):
    svc = _svc(mock_db)
    await svc.update_my_profile(ME, {"gender": value})
    svc.update_account_profile.assert_awaited_once_with(ME, {"gender": expected})


@pytest.mark.parametrize("value", ["other", "", None, "f"])
async def test_update_my_profile_rejects_bad_gender(mock_db, value):
    svc = _svc(mock_db)
    with pytest.raises(HTTPException) as exc:
        await svc.update_my_profile(ME, {"gender": value})
    assert exc.value.status_code == 400
    svc.update_account_profile.assert_not_called()


def _claim_svc(mock_db, me, record):
    svc = AccountManager(mock_db).service
    svc.get_account = AsyncMock(return_value=me)
    svc.repository.get_account_by_tybid = AsyncMock(return_value=record)
    svc.repository.create_data = AsyncMock(return_value={"id": "req-1"})
    return svc


async def test_membership_claim_code_goes_to_the_record_email_not_the_claimant(mock_db):
    me = {"id": ME, "email": "olobayokunle23@gmail.com"}
    record = {"id": "rec", "email": "kunle@club.ng", "first_name": "Kunle", "password_hash": None}
    svc = _claim_svc(mock_db, me, record)
    mock_db.select = AsyncMock(return_value=[{"n": 0}])
    with patch("src.modules.account.service.email_sender.send_email_verification", new_callable=AsyncMock) as send:
        out = await svc.request_membership_sync_otp(ME, "TYB/K030")
    assert send.await_args.kwargs["recipient_email"] == "kunle@club.ng"
    assert out["status"] == "otp" and out["destination"] == "k***@club.ng"


async def test_membership_claim_without_record_email_goes_to_staff(mock_db):
    me = {"id": ME, "email": "olobayokunle23@gmail.com"}
    record = {"id": "rec", "email": None, "password_hash": None}
    svc = _claim_svc(mock_db, me, record)
    mock_db.select = AsyncMock(return_value=[])  # no pending request yet
    with patch("src.modules.account.service.email_sender.send_email_verification", new_callable=AsyncMock) as send:
        out = await svc.request_membership_sync_otp(ME, "TYB/K030")
    send.assert_not_awaited()
    assert out == {"status": "approval", "request_id": "req-1", "message": out["message"]}
    assert svc.repository.create_data.await_args.args[1]["status"] == "pending"


async def test_membership_claim_refuses_a_record_someone_signs_in_with(mock_db):
    svc = _claim_svc(mock_db, {"id": ME}, {"id": "rec", "email": "x@y.ng", "password_hash": "h"})
    with pytest.raises(HTTPException) as exc:
        await svc.request_membership_sync_otp(ME, "K042")
    assert exc.value.status_code == 409


async def test_membership_claim_verified_code_merges_despite_different_emails(mock_db):
    from datetime import datetime, timedelta, timezone

    me = {"id": ME, "email": "olobayokunle23@gmail.com"}
    record = {"id": "rec", "email": "kunle@club.ng", "password_hash": None}
    svc = _claim_svc(mock_db, me, record)
    token = {
        "id": "t1", "attempts": 0, "is_used": False,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
        "metadata": {"tybid": "K030", "target_account_id": "rec"},
    }
    mock_db.select = AsyncMock(side_effect=[[token], [{"id": "t1"}]])
    svc._get_membership_sync_mode = AsyncMock(return_value="auto")
    svc._perform_membership_merge = AsyncMock(return_value={"merge": {}})
    await svc.verify_membership_sync_otp(ME, "K030", "123456")
    assert svc._perform_membership_merge.await_args.kwargs["enforce_email_match"] is False


async def test_membership_link_candidates_hide_dismissed_pairs(mock_db):
    svc = AccountManager(mock_db).service
    mock_db.select = AsyncMock(return_value=[])
    await svc.list_membership_link_candidates("acc")
    query, params = mock_db.select.call_args.args
    assert "d.status = 'rejected'" in query and params == ("acc",)


async def test_promotion_to_staff_emails_set_password_link_only_without_password(mock_db):
    from src.modules.account import router as account_router

    with patch("src.modules.authentication.service.AuthenticationService.send_set_password_link",
               new_callable=AsyncMock, return_value=True) as send:
        result = {}
        await account_router._send_set_password_if_promoted(
            mock_db, {"account_type": "golfer", "password_hash": None, "email": "s@y.ng"},
            {"account_type": "staff"}, result)
        assert send.await_count == 1 and result["set_password_email_sent"] is True

        for before, payload in (
            ({"account_type": "golfer", "password_hash": "h", "email": "s@y.ng"}, {"account_type": "staff"}),
            ({"account_type": "staff", "password_hash": None, "email": "s@y.ng"}, {"account_type": "staff"}),
            ({"account_type": "golfer", "password_hash": None, "email": "s@y.ng"}, {"first_name": "S"}),
        ):
            await account_router._send_set_password_if_promoted(mock_db, before, payload, {})
        assert send.await_count == 1


async def test_account_list_filters_status_membership_and_login(mock_db):
    svc = AccountManager(mock_db).service
    svc.repository.get_accounts_with_membership_count = AsyncMock(return_value=0)
    svc.repository.get_accounts_with_membership = AsyncMock(return_value=[])
    await svc.get_accounts_with_membership(
        {"is_active": "false", "member": "no", "has_login": "yes", "is_verified": "true"}
    )
    where = svc.repository.get_accounts_with_membership_count.await_args.args[0]
    assert "a.is_active = false" in where and "a.is_active = true" not in where
    assert "NOT COALESCE(a.membership_number IS NOT NULL, false)" in where
    assert "COALESCE(a.password_hash IS NOT NULL, false)" in where
    assert "COALESCE(a.is_verified, false)" in where

    await svc.get_accounts_with_membership({"is_active": "all"})
    where = svc.repository.get_accounts_with_membership_count.await_args.args[0]
    assert "a.is_active" not in where


async def test_account_list_sorts_by_whitelisted_columns_only(mock_db):
    svc = AccountManager(mock_db).service
    svc.repository.get_accounts_with_membership_count = AsyncMock(return_value=0)
    svc.repository.get_accounts_with_membership = AsyncMock(return_value=[])
    await svc.get_accounts_with_membership({"sort_by": "name", "sort_dir": "asc"})
    assert svc.repository.get_accounts_with_membership.await_args.kwargs["order_by"] == (
        "lower(a.last_name) ASC NULLS LAST, lower(a.first_name) ASC NULLS LAST"
    )
    await svc.get_accounts_with_membership({"sort_by": "1; DROP TABLE accounts", "sort_dir": "x"})
    assert svc.repository.get_accounts_with_membership.await_args.kwargs["order_by"] == "a.created_at DESC NULLS LAST"


def test_other_accounts_follow_the_staff_role_not_account_type():
    from src.core.access import MANAGE
    from src.modules.account.router import require_self_or_staff

    support_only = {"sub": "s1", "account_type": "staff", "permissions": {"support": "manage"}}
    accounts_viewer = {"sub": "s2", "account_type": "staff", "permissions": {"accounts": "view"}}
    with pytest.raises(Exception) as denied:
        require_self_or_staff(support_only, "golfer1")
    assert getattr(denied.value, "status_code", None) == 403
    require_self_or_staff(accounts_viewer, "golfer1")  # read: allowed
    with pytest.raises(Exception):
        require_self_or_staff(accounts_viewer, "golfer1", MANAGE)  # write: needs manage
    require_self_or_staff({"sub": "golfer1", "account_type": "golfer"}, "golfer1", MANAGE)  # self-service


async def test_create_guest_account_never_edits_an_existing_account(mock_db):
    """Naming someone in a booking or round must not repoint their email or
    phone (that would let the namer reset their password)."""
    manager = AccountManager(mock_db)
    victim = {"id": "victim", "email": "victim@golfmail.ng", "phone_number": "+2348000000001", "first_name": "Ada", "last_name": "Obi"}
    manager.service.get_account_by_phone = AsyncMock(return_value=victim)
    manager.service.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.update_data = AsyncMock()
    manager.service.repository.create_data = AsyncMock()

    result = await manager.create_guest_account(
        {"first_name": "Evil", "last_name": "Person", "phone_number": "+2348000000001", "email": "attacker@golfmail.ng"}
    )

    assert result["id"] == "victim"
    manager.service.repository.update_data.assert_not_awaited()
    manager.service.repository.create_data.assert_not_awaited()
