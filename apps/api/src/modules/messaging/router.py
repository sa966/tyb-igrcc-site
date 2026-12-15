"""
Messaging router for handling chat conversations and messages.
"""
import logging
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, Query, Request
from oguild.response import Error, Ok
from src.utils.response import OkList

from src.modules.messaging.manager import MessagingManager
from src import Database, get_db
from src.utils.serializer import serialize_request, serialize_response

logger = logging.getLogger(__name__)

messaging = APIRouter(tags=["Messaging"])


@messaging.post("/conversations/")
async def create_conversation(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a new conversation.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    payload = serialize_request(await request.json())
    
    conversation_type = payload.get("type", "direct")
    name = payload.get("name")
    description = payload.get("description")
    type_id = payload.get("type_id")  # For round-based chats
    participants = payload.get("participants", [])
    
    # Add current user to participants if not already included
    if user_id not in participants:
        participants.append(user_id)
    
    result = await messaging_service.create_conversation(
        conversation_type=conversation_type,
        created_by=user_id,
        participants=participants,
        name=name,
        description=description,
        type_id=type_id
    )
    
    return Ok(data=serialize_response(result))


@messaging.get("/conversations/")
async def get_conversations(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all conversations for the current user.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    conversations = await messaging_service.get_user_conversations(user_id)
    
    return OkList(data=serialize_response(conversations))


@messaging.get("/conversations/{conversation_id}/")
async def get_conversation(
    conversation_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get a specific conversation with participants.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    conversation = await messaging_service.get_conversation(
        conversation_id, user_id
    )
    
    return Ok(data=serialize_response(conversation))


@messaging.get("/conversations/{conversation_id}/messages/")
async def get_conversation_messages(
    conversation_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get messages for a conversation.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")

    if not user_id:
        raise Error("Authentication required", 401)

    query_params = serialize_request(dict(request.query_params))
    limit = int(query_params.get("limit", 50))
    offset = int(query_params.get("offset", 0))

    if limit < 1 or limit > 100:
        limit = 50
    if offset < 0:
        offset = 0

    messages = await messaging_service.get_conversation_messages(
        conversation_id=conversation_id,
        user_id=user_id,
        limit=limit,
        offset=offset
    )

    return OkList(data=serialize_response(messages))


@messaging.post("/conversations/{conversation_id}/messages/")
async def send_message(
    conversation_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Send a message to a conversation.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    payload = serialize_request(await request.json())
    
    content = payload.get("content")
    message_type = payload.get("message_type", "text")
    metadata = payload.get("metadata")
    reply_to_id = payload.get("reply_to_id")
    
    if not content:
        raise Error("Message content is required", 400)
    
    message = await messaging_service.send_message(
        conversation_id=conversation_id,
        sender_id=user_id,
        content=content,
        message_type=message_type,
        metadata=metadata,
        reply_to_id=reply_to_id
    )
    
    return Ok(data=serialize_response(message))


@messaging.get("/messages/{message_id}/")
async def get_message(
    message_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get a specific message.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    message = await messaging_service.get_message(message_id, user_id)
    
    return Ok(data=serialize_response(message))


@messaging.post("/conversations/{conversation_id}/read/")
async def mark_conversation_as_read(
    conversation_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Mark a conversation as read for the current user.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    await messaging_service.mark_conversation_as_read(conversation_id, user_id)
    
    return Ok(message="Conversation marked as read")


# Convenience endpoints for common use cases

@messaging.post("/direct-messages/")
async def create_direct_message(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create or get existing direct message conversation with another user.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    payload = serialize_request(await request.json())
    other_user_id = payload.get("user_id")
    
    if not other_user_id:
        raise Error("User ID is required", 400)
    
    if other_user_id == user_id:
        raise Error("Cannot create direct message with yourself", 400)
    
    conversation = await messaging_service.create_conversation(
        conversation_type="direct",
        created_by=user_id,
        participants=[user_id, other_user_id]
    )
    
    return Ok(data=serialize_response(conversation))


@messaging.post("/group-chats/")
async def create_group_chat(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a group chat conversation.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    payload = serialize_request(await request.json())
    
    name = payload.get("name")
    description = payload.get("description")
    participants = payload.get("participants", [])
    
    if not name:
        raise Error("Group name is required", 400)
    
    if len(participants) < 1:
        raise Error("At least one other participant is required", 400)
    
    # Add current user to participants
    if user_id not in participants:
        participants.append(user_id)
    
    conversation = await messaging_service.create_conversation(
        conversation_type="group",
        created_by=user_id,
        participants=participants,
        name=name,
        description=description
    )
    
    return Ok(data=serialize_response(conversation))


@messaging.post("/round-chats/")
async def create_round_chat(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a chat conversation for a round.
    """
    messaging_service = MessagingManager(db)
    current_user = serialize_request(request.state.current_user)
    user_id = current_user.get("sub")
    
    if not user_id:
        raise Error("Authentication required", 401)
    
    payload = serialize_request(await request.json())
    
    round_id = payload.get("round_id")
    participants = payload.get("participants", [])
    
    if not round_id:
        raise Error("Round ID is required", 400)
    
    # Add current user to participants
    if user_id not in participants:
        participants.append(user_id)
    
    conversation = await messaging_service.create_conversation(
        conversation_type="round",
        created_by=user_id,
        participants=participants,
        name=f"Round Chat",
        type_id=round_id
    )
    
    return Ok(data=serialize_response(conversation))
