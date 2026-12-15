
import pytest
from unittest.mock import AsyncMock, Mock, patch
from fastapi import HTTPException
from oguild.response import Error
from src.modules.account.manager import AccountManager

pytestmark = pytest.mark.asyncio

async def test_link_membership_success(mock_db):
    manager = AccountManager(mock_db)
    current_user_id = "temp_google_acc"
    tybid = "T999"

    current_account = {
        "id": current_user_id,
        "email": "google@example.com",
        "username": "google_user",
        "profile_image_url": "http://pic.jpg",
        "password_hash": "hash",
        "is_verified": True
    }

    target_account = {
        "id": "real_acc",
        "tybid": "T999",
        "email": None, 
        "username": None
    }

    manager.service.repository.get_account_by_tybid = AsyncMock(return_value=target_account)
    # get_account_basic_info is used in service
    manager.service.repository.get_account_basic_info = AsyncMock(side_effect=lambda id: current_account if str(id) == current_user_id else target_account)

    manager.service.repository.update_account = AsyncMock()
    manager.service.repository.delete_account = AsyncMock()
    # AccountService calls create_data for sessions
    manager.service.repository.create_data = AsyncMock()
    
    # get_account_profile is called at end
    manager.service.get_account_profile = AsyncMock(return_value={"id": "real_acc", "email": "google@example.com"})

    manager.service.auth.generate_token_pair = Mock(return_value={"access_token": "new_t", "refresh_token": "new_r"})
    manager.service.auth.hash_token = Mock(return_value="h")

    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    manager.service.repository.db.transaction = Mock(return_value=mock_transaction)

    with pytest.raises(HTTPException) as exc:
        await manager.link_membership(current_user_id, tybid)
    assert exc.value.status_code == 410


async def test_link_membership_mismatch_email(mock_db):
    manager = AccountManager(mock_db)
    current_acc = {"id": "c1", "email": "user@example.com"}
    target_acc = {"id": "t1", "tybid": "T1", "email": "other@example.com"} 

    manager.service.repository.get_account_by_tybid = AsyncMock(return_value=target_acc)
    manager.service.repository.get_account_basic_info = AsyncMock(return_value=current_acc)

    with pytest.raises(HTTPException) as exc:
        await manager.link_membership("c1", "T1")
    assert exc.value.status_code == 410
