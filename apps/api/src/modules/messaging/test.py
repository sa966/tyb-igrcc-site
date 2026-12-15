"""
Tests for messaging module.
"""
import pytest
from unittest.mock import AsyncMock, Mock, patch
from oguild.response import Error

from src.modules.messaging.manager import MessagingManager


pytestmark = pytest.mark.asyncio


# Manager tests - create_conversation
async def test_create_conversation_success(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    conversation_data = {"id": "c1", "name": "Chat", "type": "direct", "created_by": sample_account_id}
    participants_data = [{"id": "p1", "conversation_id": "c1", "user_id": sample_account_id}]
    
    # Mock repository methods
    manager.service.repository.get_conversation = AsyncMock(return_value=conversation_data)
    manager.service.repository.get_conversation_participants = AsyncMock(return_value=participants_data)
    manager.service.repository.find_direct_conversation = AsyncMock(return_value=None)

    # Mock SERVICE create_data
    # create_conversation calls create_data for conversation then loop for participants
    # We just return the conv data for the first call
    conversation_create_return = {"id": "c1", "name": "Chat"}
    manager.service.create_data = AsyncMock(side_effect=[
        conversation_create_return, # conversations
        None, # participants
        None # participants
    ])

    mock_db.select = AsyncMock(return_value=[])  # No existing conversation
    
    result = await manager.create_conversation(
        conversation_type="direct",
        created_by=sample_account_id,
        participants=[sample_account_id, "u2"],
        name="Chat",
    )
    assert result["id"] == "c1"


async def test_create_conversation_direct_wrong_participant_count(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = MessagingManager(mock_db)
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_conversation(
            conversation_type="direct",
            created_by=sample_account_id,
            participants=[sample_account_id, "u2", "u3"],  # 3 participants, should be 2
            name="Chat",
        )
    assert exc_info.value.status_code == 400


async def test_create_conversation_group_insufficient_participants(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = MessagingManager(mock_db)
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_conversation(
            conversation_type="group",
            created_by=sample_account_id,
            participants=[sample_account_id],  # Only 1 participant, need at least 2
            name="Chat",
        )
    assert exc_info.value.status_code == 400


async def test_create_conversation_finds_existing_direct(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    existing_conversation = {"id": "c1", "name": "Existing Chat"}
    
    # Mock repository find_direct_conversation to return ID
    manager.service.repository.find_direct_conversation = AsyncMock(return_value="c1")
    manager.service.repository.get_conversation = AsyncMock(return_value=existing_conversation)

    result = await manager.create_conversation(
        conversation_type="direct",
        created_by=sample_account_id,
        participants=[sample_account_id, "u2"],
        name="Chat",
    )
    assert result["id"] == "c1"


async def test_create_conversation_group_success(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    conversation_data = {"id": "c1", "name": "Group Chat", "type": "group"}
    participants_data = [{"id": "p1"}, {"id": "p2"}, {"id": "p3"}]
    
    manager.service.repository.get_conversation = AsyncMock(return_value=conversation_data)
    manager.service.repository.get_conversation_participants = AsyncMock(return_value=participants_data)
    
    conversation_create_return = {"id": "c1"}
    manager.service.create_data = AsyncMock(side_effect=[
        conversation_create_return,
        None, None, None
    ])
    
    mock_db.select = AsyncMock(return_value=[])

    result = await manager.create_conversation(
        conversation_type="group",
        created_by=sample_account_id,
        participants=[sample_account_id, "u2", "u3"],
        name="Group Chat",
    )
    assert result["id"] == "c1"


# Manager tests - get_conversation
async def test_get_conversation_success(mock_db):
    manager = MessagingManager(mock_db)
    conversation_data = {
        "id": "c1",
        "name": "Chat",
        "description": None,
        "type": "direct",
        "type_id": None,
        "created_by": "u1",
        "is_active": True,
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
        "participant_count": 2
    }
    participants_data = [
        {"id": "p1", "user_id": "u1", "role": "admin", "joined_at": None, "last_read_at": None, "first_name": "User", "last_name": "One", "profile_image_url": None},
        {"id": "p2", "user_id": "u2", "role": "member", "joined_at": None, "last_read_at": None, "first_name": "User", "last_name": "Two", "profile_image_url": None}
    ]
    
    manager.service.repository.get_conversation = AsyncMock(return_value=conversation_data)
    manager.service.repository.get_conversation_participants = AsyncMock(return_value=participants_data)
    
    result = await manager.get_conversation("c1")
    assert result["id"] == "c1"
    assert "participants" in result


async def test_get_conversation_not_found(mock_db):
    from fastapi import HTTPException
    manager = MessagingManager(mock_db)
    manager.service.repository.get_conversation = AsyncMock(return_value=None)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.get_conversation("missing")
    assert exc_info.value.status_code == 404


# Manager tests - get_user_conversations
async def test_get_user_conversations_success(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    conversations_data = [
        {
            "id": "c1",
            "name": "Chat 1",
            "description": None,
            "type": "direct",
            "type_id": None,
            "created_by": "u1",
            "is_active": True,
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T00:00:00",
            "last_read_at": None,
            "participant_count": 2,
            "last_message": "Hello",
            "last_message_at": "2024-01-01T00:00:00"
        },
        {
            "id": "c2",
            "name": "Chat 2",
            "description": None,
            "type": "group",
            "type_id": None,
            "created_by": "u1",
            "is_active": True,
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T00:00:00",
            "last_read_at": None,
            "participant_count": 3,
            "last_message": None,
            "last_message_at": None
        }
    ]
    
    manager.service.repository.get_user_conversations = AsyncMock(return_value=conversations_data)
    
    result = await manager.get_user_conversations(sample_account_id)
    assert isinstance(result, list)
    assert len(result) == 2


# Manager tests - send_message
async def test_send_message_success(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    # Mock participant check
    manager.service.repository.is_participant = AsyncMock(return_value=True)
    
    message_data = {
        "id": "m1",
        "conversation_id": "c1",
        "sender_id": sample_account_id,
        "content": "Hello",
        "message_type": "text"
    }
    
    # Mock service methods
    manager.service.create_data = AsyncMock(return_value=message_data)
    manager.service.update_data = AsyncMock(return_value=True)
    manager.service.repository.get_message = AsyncMock(return_value=message_data)
    
    # Patch the broadcast method on the SERVICE
    with patch.object(manager.service, "_broadcast_message_to_conversation", new_callable=AsyncMock):
        result = await manager.send_message(
            conversation_id="c1",
            sender_id=sample_account_id,
            content="Hello"
        )
        assert result["id"] == "m1"


async def test_send_message_not_participant(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = MessagingManager(mock_db)
    manager.service.repository.is_participant = AsyncMock(return_value=False)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.send_message(
            conversation_id="c1",
            sender_id=sample_account_id,
            content="Hello"
        )
    assert exc_info.value.status_code == 403


async def test_send_message_includes_metadata_and_reply(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    # Participant check passes
    manager.service.repository.is_participant = AsyncMock(return_value=True)

    created_message = {
        "id": "m1",
        "conversation_id": "c1",
        "sender_id": sample_account_id,
        "content": "Hello",
        "message_type": "text",
    }
    
    message_with_meta = {
        **created_message,
        "metadata": {"foo": "bar"},
        "reply_to_id": "m0",
    }

    manager.service.create_data = AsyncMock(return_value=created_message)
    manager.service.update_data = AsyncMock(return_value=True)
    manager.service.repository.get_message = AsyncMock(return_value=message_with_meta)

    with patch.object(manager.service, "_broadcast_message_to_conversation", new_callable=AsyncMock):
        result = await manager.send_message(
            conversation_id="c1",
            sender_id=sample_account_id,
            content="Hello",
            metadata={"foo": "bar"},
            reply_to_id="m0",
        )
        assert result["metadata"] == {"foo": "bar"}
        assert result["reply_to_id"] == "m0"


# Manager tests - get_message
async def test_get_message_success(mock_db):
    manager = MessagingManager(mock_db)
    message_data = {
        "id": "m1",
        "conversation_id": "c1",
        "sender_id": "u1",
        "content": "Hello",
        "message_type": "text",
        "metadata": None,
        "reply_to_id": None,
        "is_edited": False,
        "edited_at": None,
        "is_deleted": False,
        "deleted_at": None,
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
        "first_name": "User",
        "last_name": "One",
        "profile_image_url": None
    }
    
    manager.service.repository.get_message = AsyncMock(return_value=message_data)
    
    result = await manager.get_message("m1")
    assert result["id"] == "m1"


async def test_get_message_not_found(mock_db):
    from fastapi import HTTPException
    manager = MessagingManager(mock_db)
    manager.service.repository.get_message = AsyncMock(return_value=None)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.get_message("missing")
    assert exc_info.value.status_code == 404


# Manager tests - get_conversation_messages
async def test_get_conversation_messages_success(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    # Mock participant check
    manager.service.repository.is_participant = AsyncMock(return_value=True)
    
    messages = [
        {
            "id": "m1", "conversation_id": "c1", "sender_id": "u1", "content": "Hello",
            "message_type": "text", "metadata": None, "reply_to_id": None,
            "is_edited": False, "edited_at": None, "is_deleted": False, "deleted_at": None,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00",
            "first_name": "User", "last_name": "One", "profile_image_url": None
        },
        {
            "id": "m2", "conversation_id": "c1", "sender_id": "u2", "content": "Hi",
            "message_type": "text", "metadata": None, "reply_to_id": None,
            "is_edited": False, "edited_at": None, "is_deleted": False, "deleted_at": None,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00",
            "first_name": "User", "last_name": "Two", "profile_image_url": None
        }
    ]
    
    manager.service.repository.get_conversation_messages = AsyncMock(return_value=messages)
    
    result = await manager.get_conversation_messages("c1", sample_account_id, limit=50, offset=0)
    assert isinstance(result, list)
    assert len(result) == 2


async def test_get_conversation_messages_not_participant(mock_db, sample_account_id):
    from fastapi import HTTPException
    manager = MessagingManager(mock_db)
    manager.service.repository.is_participant = AsyncMock(return_value=False)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.get_conversation_messages("c1", sample_account_id)
    assert exc_info.value.status_code == 403


# Manager tests - mark_conversation_as_read
async def test_mark_conversation_as_read_success(mock_db, sample_account_id):
    manager = MessagingManager(mock_db)
    # Mock repository mark_conversation_as_read
    manager.service.repository.mark_conversation_as_read = AsyncMock(return_value=True)
    
    await manager.mark_conversation_as_read("c1", sample_account_id)
    manager.service.repository.mark_conversation_as_read.assert_called_once()


# Router tests
async def test_create_conversation_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import create_conversation
    
    mock_request.json = AsyncMock(return_value={
        "type": "direct",
        "participants": [sample_account_id, "u2"],
        "name": "Chat"
    })
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_conversation = AsyncMock(return_value={"id": "c1", "name": "Chat"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await create_conversation(mock_request, mock_db)
        assert result is not None


async def test_create_conversation_endpoint_missing_auth(mock_db, mock_request):
    from src.modules.messaging.router import create_conversation
    from fastapi import HTTPException
    
    mock_request.json = AsyncMock(return_value={"type": "direct"})
    mock_request.state.current_user = {}
    
    with pytest.raises(HTTPException) as exc_info:
        await create_conversation(mock_request, mock_db)
    assert exc_info.value.status_code == 401


async def test_get_conversations_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import get_conversations
    
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_user_conversations = AsyncMock(return_value=[
            {"id": "c1", "name": "Chat 1"}
        ])
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_conversations(mock_request, mock_db)
        assert result is not None


async def test_get_conversation_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import get_conversation
    
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_conversation = AsyncMock(return_value={"id": "c1", "name": "Chat"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_conversation("c1", mock_request, mock_db)
        assert result is not None


async def test_get_conversation_messages_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import get_conversation_messages
    
    mock_request.state.current_user = {"sub": sample_account_id}
    # Mock query params
    mock_request.query_params = {"limit": "50", "offset": "0"}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        # Mocking list return
        mock_manager_instance.get_conversation_messages = AsyncMock(return_value=[
            {"id": "m1", "content": "Hello"}
        ])
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_conversation_messages("c1", mock_request, db=mock_db)
        assert result is not None


async def test_send_message_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import send_message
    
    mock_request.json = AsyncMock(return_value={"content": "Hello"})
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.send_message = AsyncMock(return_value={"id": "m1", "content": "Hello"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await send_message("c1", mock_request, mock_db)
        assert result is not None


async def test_send_message_endpoint_missing_content(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import send_message
    from fastapi import HTTPException
    
    mock_request.json = AsyncMock(return_value={})
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_mgr.return_value = mock_manager_instance
        
        with pytest.raises(HTTPException) as exc_info:
            await send_message("c1", mock_request, mock_db)
        assert exc_info.value.status_code == 400


async def test_get_message_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import get_message
    
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_message = AsyncMock(return_value={"id": "m1", "content": "Hello"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_message("m1", mock_request, mock_db)
        assert result is not None


async def test_mark_conversation_as_read_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import mark_conversation_as_read
    
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.mark_conversation_as_read = AsyncMock(return_value=True)
        mock_mgr.return_value = mock_manager_instance
        
        result = await mark_conversation_as_read("c1", mock_request, mock_db)
        assert result is not None


async def test_create_direct_message_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import create_direct_message

    # Real clients send camelCase; serialize_request converts it to snake_case
    # before the router reads it, so exercise that real conversion here too.
    mock_request.json = AsyncMock(return_value={"userId": "u2"})
    mock_request.state.current_user = {"sub": sample_account_id}

    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_conversation = AsyncMock(return_value={"id": "c1", "type": "direct"})
        mock_mgr.return_value = mock_manager_instance

        result = await create_direct_message(mock_request, mock_db)
        assert result is not None


async def test_create_direct_message_self(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import create_direct_message
    from fastapi import HTTPException
    
    mock_request.json = AsyncMock(return_value={"userId": sample_account_id})
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_mgr.return_value = mock_manager_instance
        
        with patch("src.modules.messaging.router.serialize_request", side_effect=lambda x: x):
            with pytest.raises(HTTPException) as exc_info:
                await create_direct_message(mock_request, mock_db)
            assert exc_info.value.status_code == 400


async def test_create_group_chat_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import create_group_chat
    
    mock_request.json = AsyncMock(return_value={
        "name": "Group Chat",
        "participants": ["u2", "u3"]
    })
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_conversation = AsyncMock(return_value={"id": "c1", "type": "group"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await create_group_chat(mock_request, mock_db)
        assert result is not None


async def test_create_group_chat_missing_name(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import create_group_chat
    from fastapi import HTTPException
    
    mock_request.json = AsyncMock(return_value={"participants": ["u2"]})
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_mgr.return_value = mock_manager_instance
        
        with pytest.raises(HTTPException) as exc_info:
            await create_group_chat(mock_request, mock_db)
        assert exc_info.value.status_code == 400


async def test_create_round_chat_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import create_round_chat
    
    mock_request.json = AsyncMock(return_value={
        "roundId": "r1",
        "participants": ["u2", "u3"]
    })
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_conversation = AsyncMock(return_value={"id": "c1", "type": "round"})
        mock_mgr.return_value = mock_manager_instance

        result = await create_round_chat(mock_request, mock_db)
        assert result is not None


async def test_create_round_chat_missing_round_id(mock_db, mock_request, sample_account_id):
    from src.modules.messaging.router import create_round_chat
    from fastapi import HTTPException
    
    mock_request.json = AsyncMock(return_value={"participants": ["u2"]})
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.messaging.router.MessagingManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_mgr.return_value = mock_manager_instance
        
        with patch("src.modules.messaging.router.serialize_request", side_effect=lambda x: x):
            with pytest.raises(HTTPException) as exc_info:
                await create_round_chat(mock_request, mock_db)
            assert exc_info.value.status_code == 400


# ---------------------------------------------- participant checks (audit fix)


async def test_get_conversation_requires_participant(mock_db):
    from fastapi import HTTPException
    from src.modules.messaging.manager import MessagingManager

    manager = MessagingManager(mock_db)
    manager.service.repository.get_conversation = AsyncMock(return_value={"id": "c1"})
    manager.service.repository.is_participant = AsyncMock(return_value=False)
    manager.service.repository.get_conversation_participants = AsyncMock(return_value=[])
    with pytest.raises(HTTPException) as exc:
        await manager.get_conversation("c1", "outsider")
    assert exc.value.status_code == 403
    manager.service.repository.is_participant = AsyncMock(return_value=True)
    assert (await manager.get_conversation("c1", "member"))["id"] == "c1"


async def test_get_message_requires_participant(mock_db):
    from fastapi import HTTPException
    from src.modules.messaging.manager import MessagingManager

    manager = MessagingManager(mock_db)
    manager.service.repository.get_message = AsyncMock(
        return_value={"id": "m1", "conversation_id": "c1"}
    )
    manager.service.repository.is_participant = AsyncMock(return_value=False)
    with pytest.raises(HTTPException) as exc:
        await manager.get_message("m1", "outsider")
    assert exc.value.status_code == 403
    manager.service.repository.is_participant.assert_awaited_once_with("c1", "outsider")


async def test_mark_read_requires_participant(mock_db):
    from fastapi import HTTPException
    from src.modules.messaging.manager import MessagingManager

    manager = MessagingManager(mock_db)
    manager.service.repository.is_participant = AsyncMock(return_value=False)
    manager.service.repository.mark_conversation_as_read = AsyncMock()
    with pytest.raises(HTTPException):
        await manager.mark_conversation_as_read("c1", "outsider")
    manager.service.repository.mark_conversation_as_read.assert_not_called()


async def test_routes_pass_caller_to_participant_checks(mock_db, mock_request):
    from src.modules.messaging.router import get_conversation, get_message

    mock_request.state.current_user = {"sub": "u1"}
    with patch("src.modules.messaging.router.MessagingManager") as mgr:
        mgr.return_value.get_conversation = AsyncMock(return_value={"id": "c1"})
        mgr.return_value.get_message = AsyncMock(return_value={"id": "m1"})
        await get_conversation("c1", mock_request, mock_db)
        await get_message("m1", mock_request, mock_db)
        mgr.return_value.get_conversation.assert_awaited_once_with("c1", "u1")
        mgr.return_value.get_message.assert_awaited_once_with("m1", "u1")
