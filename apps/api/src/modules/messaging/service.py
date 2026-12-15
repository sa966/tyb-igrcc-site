"""
Messaging Service
"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from oguild.response import Error

from src import Database, logger
from src.core.manager import BaseManager
from src.core.websocket import manager
from src.services.pubsub import redis_pubsub

from .repository import MessagingRepository


class MessagingService(BaseManager):
    def __init__(self, db: Database):
        super().__init__(db)
        self.repository = MessagingRepository(db)
        self.redis_pubsub = redis_pubsub

    async def create_conversation(
        self,
        conversation_type: str,
        created_by: str,
        participants: List[str],
        name: Optional[str] = None,
        description: Optional[str] = None,
        type_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a new conversation.
        """
        if conversation_type == "direct" and len(participants) != 2:
            raise Error("Direct conversations must have exactly 2 participants", 400)

        if conversation_type == "group" and len(participants) < 2:
            raise Error("Group conversations must have at least 2 participants", 400)

        # Check if direct conversation already exists
        if conversation_type == "direct":
            existing_id = await self.repository.find_direct_conversation(
                participants[0], participants[1]
            )
            if existing_id:
                return await self.repository.get_conversation(existing_id)

        conversation_data = {
            "name": name,
            "description": description,
            "type": conversation_type,
            "type_id": type_id,
            "created_by": created_by,
        }

        async with self.db.transaction():
            # Create conversation
            conversation = await self.create_data("conversations", conversation_data)
            conversation_id = conversation["id"]

            # Add participants
            participant_data = []
            for participant_id in participants:
                participant_data.append(
                    {
                        "conversation_id": conversation_id,
                        "user_id": participant_id,
                        "role": "admin" if participant_id == created_by else "member",
                    }
                )

            await self.create_data("conversation_participants", participant_data)

            # Get full conversation with participants, which is handled in repository
            convo = await self.repository.get_conversation(conversation_id)
            convo["participants"] = await self.repository.get_conversation_participants(
                conversation_id
            )
            convo["participant_count"] = len(convo["participants"])
            return convo

    async def send_message(
        self,
        conversation_id: str,
        sender_id: str,
        content: str,
        message_type: str = "text",
        metadata: Optional[Dict[str, Any]] = None,
        reply_to_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send a message to a conversation.
        """
        # Verify user is participant
        if not await self.repository.is_participant(conversation_id, sender_id):
            raise Error("User is not a participant in this conversation", 403)

        message_data = {
            "conversation_id": conversation_id,
            "sender_id": sender_id,
            "content": content,
            "message_type": message_type,
            "metadata": json.dumps(metadata) if metadata else None,
            "reply_to_id": reply_to_id,
        }

        async with self.db.transaction():
            # Create message
            message = await self.create_data("messages", message_data)

            # Update conversation updated_at
            await self.update_data(
                "conversations", conversation_id, {"updated_at": datetime.utcnow()}
            )

            # Get full message with sender info
            full_message = await self.repository.get_message(message["id"])

            # Send via WebSocket to all participants
            await self._broadcast_message_to_conversation(conversation_id, full_message)

            return full_message

    async def _broadcast_message_to_conversation(
        self, conversation_id: str, message: Dict[str, Any]
    ):
        """
        Broadcast message to all conversation participants via WebSocket.
        """
        # Get all active participants
        participant_ids = await self.repository.get_active_participant_ids(
            conversation_id
        )

        # Send message to each participant
        message_json = json.dumps(
            {
                "type": "message",
                "conversation_id": conversation_id,
                "message": message,
            },
            default=str,
        )

        for user_id in participant_ids:
            await manager.send_personal_message(message_json, user_id)

        # Also publish to Redis channel
        await self.redis_pubsub.publish_message(
            f"conversation:{conversation_id}",
            {
                "type": "message",
                "conversation_id": conversation_id,
                "message": message,
            },
        )

    async def get_conversation(
        self, conversation_id: str, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get conversation with participants. When `user_id` is given (every
        HTTP caller), only a participant may read it.
        """
        conversation = await self.repository.get_conversation(conversation_id)
        if not conversation:
            raise Error("Conversation not found", 404)
        if user_id is not None and not await self.repository.is_participant(
            conversation_id, user_id
        ):
            raise Error("User is not a participant in this conversation", 403)

        conversation["participants"] = await self.repository.get_conversation_participants(
            conversation_id
        )
        conversation["participant_count"] = len(conversation["participants"])
        return conversation

    async def get_user_conversations(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Get all conversations for a user.
        """
        return await self.repository.get_user_conversations(user_id)

    async def get_message(
        self, message_id: str, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get a single message. When `user_id` is given, the caller must be a
        participant of the message's conversation.
        """
        message = await self.repository.get_message(message_id)
        if not message:
            raise Error("Message not found", 404)
        if user_id is not None and not await self.repository.is_participant(
            str(message.get("conversation_id")), user_id
        ):
            raise Error("User is not a participant in this conversation", 403)
        return message

    async def get_conversation_messages(
        self, conversation_id: str, user_id: str, limit: int = 50, offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get messages for a conversation.
        """
        # Verify user is participant
        if not await self.repository.is_participant(conversation_id, user_id):
            raise Error("User is not a participant in this conversation", 403)

        return await self.repository.get_conversation_messages(
            conversation_id, limit, offset
        )

    async def mark_conversation_as_read(self, conversation_id: str, user_id: str):
        """
        Mark conversation as read for a user.
        """
        if not await self.repository.is_participant(conversation_id, user_id):
            raise Error("User is not a participant in this conversation", 403)
        await self.repository.mark_conversation_as_read(conversation_id, user_id)
