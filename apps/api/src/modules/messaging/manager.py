"""
Messaging manager for handling chat conversations and messages.
"""
import logging
from typing import Any, Dict, List, Optional

from src import Database
from src.core.manager import BaseManager

from .repository import MessagingRepository
from .service import MessagingService

logger = logging.getLogger(__name__)


class MessagingManager(BaseManager):
    """
    Manager for handling messaging functionality.
    """

    def __init__(self, db: Database):
        super().__init__(db)
        self.repository = MessagingRepository(db)
        self.service = MessagingService(db)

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
        return await self.service.create_conversation(
            conversation_type, created_by, participants, name, description, type_id
        )

    async def get_conversation(
        self, conversation_id: str, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get conversation with participants.
        """
        return await self.service.get_conversation(conversation_id, user_id)

    async def get_user_conversations(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Get all conversations for a user.
        """
        return await self.service.get_user_conversations(user_id)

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
        return await self.service.send_message(
            conversation_id, sender_id, content, message_type, metadata, reply_to_id
        )

    async def get_message(
        self, message_id: str, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get a single message with sender information.
        """
        return await self.service.get_message(message_id, user_id)

    async def get_conversation_messages(
        self, conversation_id: str, user_id: str, limit: int = 50, offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get messages for a conversation.
        """
        return await self.service.get_conversation_messages(
            conversation_id, user_id, limit, offset
        )

    async def mark_conversation_as_read(self, conversation_id: str, user_id: str):
        """
        Mark conversation as read for a user.
        """
        await self.service.mark_conversation_as_read(conversation_id, user_id)
