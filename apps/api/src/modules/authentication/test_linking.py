
import pytest
from unittest.mock import AsyncMock, Mock, patch, MagicMock
from fastapi import HTTPException
from oguild.response import Error
from src.modules.authentication.manager import AuthenticationManager

pytestmark = pytest.mark.asyncio

async def test_register_with_tybid_success(mock_db):
    manager = AuthenticationManager(mock_db)
    payload = {
        "email": "existing@golfmail.ng",
        "password": "newpassword123",
        "first_name": "John",
        "last_name": "Doe",
        "tybid": "T001",
        "accepted_terms": True,
    }

    # Mock DB responses
    existing_account = {
        "id": "acc1",
        "email": "existing@golfmail.ng",
        "first_name": "John",
        "last_name": "Doe",
        "username": "johndoe",
        "tybid": "T001",
        "account_type": "golfer"
    }

    manager.service.repository.get_account_by_tybid = AsyncMock(return_value=existing_account)
    manager.service.repository.get_account_by_email = AsyncMock(return_value=existing_account)
    manager.service.repository.update_account = AsyncMock(return_value=True)
    manager.service.repository.create_account = AsyncMock()
    manager.service.repository.get_golfer = AsyncMock(return_value=None)
    manager.service.repository.create_golfer = AsyncMock(return_value={"id": "golf1"})
    
    manager.service.repository.create_session = AsyncMock(return_value={"id": "session1"})
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=[])
    manager.service.repository.get_account_by_id = AsyncMock(return_value=existing_account)

    manager.service.auth.hash_password = Mock(return_value="hashed_new")
    manager.service.auth.generate_token_pair = Mock(return_value={
        "access_token": "token1", "refresh_token": "refresh1"
    })
    manager.service.auth.hash_token = Mock(return_value="hashed_refresh")

    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    manager.service.repository.db.transaction = Mock(return_value=mock_transaction)

    with pytest.raises(HTTPException) as exc:
        await manager.register(payload)
    assert exc.value.status_code == 409


async def test_register_with_tybid_email_mismatch(mock_db):
    manager = AuthenticationManager(mock_db)
    payload = {
        "email": "wrong@golfmail.ng",
        "password": "password",
        "first_name": "John", "last_name": "Doe",
        "tybid": "T001",
        "accepted_terms": True,
    }

    manager.service.repository.get_account_by_tybid = AsyncMock(return_value={
        "id": "acc1",
        "email": "original@golfmail.ng",
        "tybid": "T001",
    })
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.repository.create_account = AsyncMock(return_value={"id": "new_acc"})
    manager.service.repository.create_golfer = AsyncMock(return_value={"id": "golf1"})
    manager.service.repository.create_session = AsyncMock(return_value={"id": "s1"})
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=[])
    manager.service.repository.get_account_by_id = AsyncMock(return_value={
        "id": "new_acc",
        "email": "wrong@golfmail.ng",
        "first_name": "John",
        "last_name": "Doe",
        "account_type": "golfer",
        "is_active": True,
    })

    manager.service.auth.hash_password = Mock(return_value="hashed")
    manager.service.auth.generate_token_pair = Mock(return_value={"access_token": "t", "refresh_token": "r"})
    manager.service.auth.hash_token = Mock(return_value="h")

    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    manager.service.repository.db.transaction = Mock(return_value=mock_transaction)

    with patch("src.modules.authentication.service.sender"):
        result = await manager.register(payload)
    assert result["account"]["email"] == "wrong@golfmail.ng"


async def test_register_with_handicap(mock_db):
    manager = AuthenticationManager(mock_db)
    payload = {
        "email": "new@golfmail.ng",
        "password": "password",
        "first_name": "New", "last_name": "Golfer",
        "handicap": 15.5,
        "accepted_terms": True,
    }

    manager.service.repository.get_account_by_tybid = AsyncMock(return_value=None)
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.repository.get_guest_account_by_name = AsyncMock(return_value=None)
    
    manager.service.repository.create_account = AsyncMock(return_value={"id": "new_acc"})
    manager.service.repository.create_golfer = AsyncMock(return_value={"id": "golf1"})
    
    manager.service.repository.create_session = AsyncMock(return_value={"id": "s1"})
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=[])
    manager.service.repository.get_account_by_id = AsyncMock(return_value={
        "id": "new_acc", "email": "new@golfmail.ng", "first_name": "New", "last_name": "Golfer",
        "account_type": "golfer", "is_active": True
    })

    manager.service.auth.generate_token_pair = Mock(return_value={"access_token": "t", "refresh_token": "r"})
    manager.service.auth.hash_token = Mock(return_value="h")

    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    manager.service.repository.db.transaction = Mock(return_value=mock_transaction)

    with patch("src.modules.authentication.service.sender"):
        await manager.register(payload)
        
        golfer = manager.service.repository.create_golfer.call_args.args[0]
        assert golfer["account_id"] == "new_acc"
        assert golfer["handicap"] == golfer["playing_hcp"] == 15.5
        # A handicap declared at sign-up counts as confirmed.
        assert golfer["handicap_source"] == "self_declared"
        assert golfer["handicap_confirmed_at"]
