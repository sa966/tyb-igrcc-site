"""
Messaging Repository
"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from oguild.response import Error

from src import Database


class MessagingRepository:
    def __init__(self, db: Database):
        self.db = db

    async def find_direct_conversation(
        self, user1_id: str, user2_id: str
    ) -> Optional[str]:
        """
        Find existing direct conversation ID between two users.
        """
        query = """
            SELECT c.id
            FROM conversations c
            WHERE c.type = 'direct'
            AND EXISTS (
                SELECT 1 FROM conversation_participants cp1 
                WHERE cp1.conversation_id = c.id AND cp1.user_id = $1
            )
            AND EXISTS (
                SELECT 1 FROM conversation_participants cp2 
                WHERE cp2.conversation_id = c.id AND cp2.user_id = $2
            )
            AND (
                SELECT COUNT(*) FROM conversation_participants cp 
                WHERE cp.conversation_id = c.id
            ) = 2
        """
        result = await self.db.select(query, (user1_id, user2_id))
        return result[0]["id"] if result else None

    async def get_conversation(self, conversation_id: str) -> Dict[str, Any]:
        """
        Get conversation details.
        """
        query = """
            SELECT 
                c.id,
                c.name,
                c.description,
                c.type,
                c.type_id,
                c.created_by,
                c.is_active,
                c.created_at,
                c.updated_at,
                COUNT(cp.user_id) as participant_count
            FROM conversations c
            LEFT JOIN conversation_participants cp ON c.id = cp.conversation_id AND cp.is_active = true
            WHERE c.id = $1 AND c.is_active = true
            GROUP BY c.id, c.name, c.description, c.type, c.type_id, c.created_by, c.is_active, c.created_at, c.updated_at
        """
        result = await self.db.select(query, (conversation_id,))
        if not result:
            return None
        return dict(result[0])

    async def get_conversation_participants(
        self, conversation_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get participants for a conversation.
        """
        query = """
            SELECT 
                cp.id,
                cp.user_id,
                cp.role,
                cp.joined_at,
                cp.last_read_at,
                a.first_name,
                a.last_name,
                a.profile_image_url
            FROM conversation_participants cp
            JOIN accounts a ON cp.user_id = a.id
            WHERE cp.conversation_id = $1 AND cp.is_active = true
            ORDER BY cp.joined_at ASC
        """
        result = await self.db.select(query, (conversation_id,))
        participants = []
        for p in result:
            participants.append(
                {
                    "id": str(p["id"]),
                    "user_id": str(p["user_id"]),
                    "role": p["role"],
                    "joined_at": p["joined_at"],
                    "last_read_at": p["last_read_at"],
                    "first_name": p["first_name"],
                    "last_name": p["last_name"],
                    "profile_image_url": p["profile_image_url"],
                }
            )
        return participants

    async def get_user_conversations(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Get all conversations for a user.
        """
        query = """
            SELECT DISTINCT
                c.id,
                c.name,
                c.description,
                c.type,
                c.type_id,
                c.created_by,
                c.is_active,
                c.created_at,
                c.updated_at,
                cp.last_read_at,
                COUNT(DISTINCT cp2.user_id) as participant_count,
                (
                    SELECT m.content
                    FROM messages m
                    WHERE m.conversation_id = c.id
                    AND m.is_deleted = false
                    ORDER BY m.created_at DESC
                    LIMIT 1
                ) as last_message,
                (
                    SELECT m.created_at
                    FROM messages m
                    WHERE m.conversation_id = c.id
                    AND m.is_deleted = false
                    ORDER BY m.created_at DESC
                    LIMIT 1
                ) as last_message_at
            FROM conversations c
            JOIN conversation_participants cp ON c.id = cp.conversation_id
            LEFT JOIN conversation_participants cp2 ON c.id = cp2.conversation_id AND cp2.is_active = true
            WHERE cp.user_id = $1 AND c.is_active = true AND cp.is_active = true
            GROUP BY c.id, c.name, c.description, c.type, c.type_id, c.created_by, c.is_active, c.created_at, c.updated_at, cp.last_read_at
            ORDER BY last_message_at DESC NULLS LAST, c.updated_at DESC
        """
        result = await self.db.select(query, (user_id,))
        conversations = []
        for row in result:
            conversations.append(
                {
                    "id": str(row["id"]),
                    "name": row["name"],
                    "description": row["description"],
                    "type": row["type"],
                    "type_id": str(row["type_id"]) if row["type_id"] else None,
                    "created_by": str(row["created_by"]),
                    "is_active": row["is_active"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "last_read_at": row["last_read_at"],
                    "participant_count": row["participant_count"],
                    "last_message": row["last_message"],
                    "last_message_at": row["last_message_at"],
                }
            )
        return conversations

    async def is_participant(self, conversation_id: str, user_id: str) -> bool:
        """
        Check if user is a participant.
        """
        query = """
            SELECT 1 FROM conversation_participants 
            WHERE conversation_id = $1 AND user_id = $2 AND is_active = true
        """
        result = await self.db.select(query, (conversation_id, user_id))
        return bool(result)

    async def get_message(self, message_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a single message with sender information.
        """
        query = """
            SELECT 
                m.id,
                m.conversation_id,
                m.sender_id,
                m.content,
                m.message_type,
                m.metadata,
                m.reply_to_id,
                m.is_edited,
                m.edited_at,
                m.is_deleted,
                m.deleted_at,
                m.created_at,
                m.updated_at,
                a.first_name,
                a.last_name,
                a.profile_image_url
            FROM messages m
            JOIN accounts a ON m.sender_id = a.id
            WHERE m.id = $1
        """
        result = await self.db.select(query, (message_id,))
        if not result:
            return None

        message = result[0]
        return {
            "id": str(message["id"]),
            "conversation_id": str(message["conversation_id"]),
            "sender_id": str(message["sender_id"]),
            "content": message["content"],
            "message_type": message["message_type"],
            "metadata": (
                json.loads(message["metadata"]) if message["metadata"] else None
            ),
            "reply_to_id": (
                str(message["reply_to_id"]) if message["reply_to_id"] else None
            ),
            "is_edited": message["is_edited"],
            "edited_at": message["edited_at"],
            "is_deleted": message["is_deleted"],
            "deleted_at": message["deleted_at"],
            "created_at": message["created_at"],
            "updated_at": message["updated_at"],
            "sender_first_name": message["first_name"],
            "sender_last_name": message["last_name"],
            "sender_profile_image_url": message["profile_image_url"],
        }

    async def get_conversation_messages(
        self, conversation_id: str, limit: int = 50, offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get messages for a conversation.
        """
        query = """
            SELECT 
                m.id,
                m.conversation_id,
                m.sender_id,
                m.content,
                m.message_type,
                m.metadata,
                m.reply_to_id,
                m.is_edited,
                m.edited_at,
                m.is_deleted,
                m.deleted_at,
                m.created_at,
                m.updated_at,
                a.first_name,
                a.last_name,
                a.profile_image_url
            FROM messages m
            JOIN accounts a ON m.sender_id = a.id
            WHERE m.conversation_id = $1 AND m.is_deleted = false
            ORDER BY m.created_at DESC
            LIMIT $2 OFFSET $3
        """
        result = await self.db.select(query, (conversation_id, limit, offset))

        messages = []
        for message in result:
            messages.append(
                {
                    "id": str(message["id"]),
                    "conversation_id": str(message["conversation_id"]),
                    "sender_id": str(message["sender_id"]),
                    "content": message["content"],
                    "message_type": message["message_type"],
                    "metadata": (
                        json.loads(message["metadata"])
                        if message["metadata"]
                        else None
                    ),
                    "reply_to_id": (
                        str(message["reply_to_id"])
                        if message["reply_to_id"]
                        else None
                    ),
                    "is_edited": message["is_edited"],
                    "edited_at": message["edited_at"],
                    "is_deleted": message["is_deleted"],
                    "deleted_at": message["deleted_at"],
                    "created_at": message["created_at"],
                    "updated_at": message["updated_at"],
                    "sender_first_name": message["first_name"],
                    "sender_last_name": message["last_name"],
                    "sender_profile_image_url": message["profile_image_url"],
                }
            )
        return messages

    async def mark_conversation_as_read(
        self, conversation_id: str, user_id: str
    ) -> None:
        """
        Mark conversation as read for a user.
        """
        # Note: Ideally this should be a direct DB update logic, but BaseManager 'update_data' might be used
        # Since I'm in repository, I can use direct SQL update if I want, but I need to be careful about table wrappers.
        # But 'update_data' is in BaseManager.
        # Here I will write a raw update for efficiency or use whatever abstraction is available.
        # Since I generally inherit BaseManager in Repository or Service, but Repository usually handles Raw SQL.
        # Let's use raw SQL update here as it's cleaner for a repository.
        query = """
            UPDATE conversation_participants
            SET last_read_at = $1
            WHERE conversation_id = $2 AND user_id = $3
        """
        await self.db.commit(query, (datetime.utcnow(), conversation_id, user_id))

    async def get_active_participant_ids(self, conversation_id: str) -> List[str]:
        """
        Get user IDs of active participants in a conversation.
        """
        query = """
            SELECT user_id FROM conversation_participants 
            WHERE conversation_id = $1 AND is_active = true
        """
        result = await self.db.select(query, (conversation_id,))
        return [str(row["user_id"]) for row in result]
