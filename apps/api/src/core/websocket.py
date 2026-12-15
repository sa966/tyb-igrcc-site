import asyncio
import json
from collections import defaultdict
from typing import Any, Awaitable, Callable, Dict, List, Set

from fastapi import WebSocket
from oguild.log import Logger

from src.services.cache import cache
from src.core.runtime import INSTANCE_ID

logger = Logger("websocket_manager").get_logger()


class ConnectionManager:
    """
    Manages WebSocket connections and subscriptions using Redis for persistence.
    """
    ORIGIN_FIELD = "__ws_origin_instance_id"

    def __init__(self):
        # In-memory storage for active WebSocket connections
        self.active_connections: Dict[str, Set[WebSocket]] = defaultdict(set)

        self.dashboard_subscriptions: Dict[str, Dict[WebSocket, Callable[[], Awaitable[bool]]]] = {}

        # Store channel subscriptions by channel name
        self.channel_subscriptions: Dict[str, Set[str]] = defaultdict(set)

        # Store user subscriptions by user ID
        self.user_subscriptions: Dict[str, Set[str]] = defaultdict(set)

        # Redis keys for persistent storage
        self.redis_user_key = "websocket:users"
        self.redis_subscriptions_key = "websocket:subscriptions"
        self.redis_channels_key = "websocket:channels"

    async def connect(self, websocket: WebSocket, user_id: str):
        """
        Accept a WebSocket connection and register the user.
        """
        await websocket.accept()
        self.active_connections[user_id].add(websocket)

        await self._store_user_in_redis(user_id)

        logger.info(
            f"User {user_id} connected. Total connections: {len(self.active_connections[user_id])}"
        )
        logger.debug(
            f"Active connections after connect: {list(self.active_connections.keys())}"
        )

        await self._deliver_queued_messages(user_id)

    def disconnect(self, websocket: WebSocket, user_id: str):
        """
        Remove a WebSocket connection and clean up subscriptions.
        """
        for channel in tuple(self.dashboard_subscriptions):
            self.unsubscribe_dashboard(websocket, channel)
        logger.debug(f"Disconnecting user {user_id}")
        if user_id in self.active_connections:
            self.active_connections[user_id].discard(websocket)

            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
                for channel in self.user_subscriptions.pop(user_id, ()):
                    subscribers = self.channel_subscriptions.get(channel)
                    if subscribers is not None:
                        subscribers.discard(user_id)
                        if not subscribers:
                            self.channel_subscriptions.pop(channel, None)
                logger.info(
                    f"User {user_id} disconnected. No more connections."
                )

                asyncio.create_task(self._remove_user_from_redis(user_id))
            else:
                logger.info(
                    f"User {user_id} disconnected. Remaining connections: {len(self.active_connections[user_id])}"
                )
        else:
            logger.warning(
                f"Attempted to disconnect user {user_id} who was not in active connections"
            )

    def subscribe_dashboard(self, websocket, channel, can_read):
        self.dashboard_subscriptions.setdefault(channel, {})[websocket] = can_read

    def unsubscribe_dashboard(self, websocket, channel):
        subscriptions = self.dashboard_subscriptions.get(channel)
        if subscriptions is not None:
            subscriptions.pop(websocket, None)
            if not subscriptions:
                self.dashboard_subscriptions.pop(channel, None)

    async def _send_dashboard(self, message, channel):
        subscriptions = self.dashboard_subscriptions.get(channel, {})
        for socket, can_read in tuple(subscriptions.items()):
            try:
                if await can_read():
                    if socket in subscriptions:
                        await socket.send_text(message)
                    continue
            except Exception:
                logger.warning("Could not deliver a dashboard update")
            self.unsubscribe_dashboard(socket, channel)

    async def subscribe_to_channel(self, user_id: str, channel: str):
        """
        Subscribe a user to a specific channel.
        """
        self.user_subscriptions[user_id].add(channel)
        self.channel_subscriptions[channel].add(user_id)
        logger.info(f"User {user_id} subscribed to channel: {channel}")

    async def unsubscribe_from_channel(self, user_id: str, channel: str):
        """
        Unsubscribe a user from a specific channel.
        """
        self.user_subscriptions[user_id].discard(channel)
        self.channel_subscriptions[channel].discard(user_id)

        if not self.channel_subscriptions[channel]:
            del self.channel_subscriptions[channel]

        logger.info(f"User {user_id} unsubscribed from channel: {channel}")

    async def send_personal_message(
        self,
        message: str,
        user_id: str,
        allow_redis_fallback: bool = True,
    ) -> bool:
        """
        Send a message to a specific user.
        Returns True if message was sent successfully, False if user is offline.
        """
        event_type = None
        sequence = None
        channel_hint = None
        try:
            parsed = json.loads(message)
            if isinstance(parsed, dict):
                event_type = parsed.get("type")
                sequence = parsed.get("sequence")
                channel_hint = parsed.get("channel")
        except Exception:
            pass

        logger.debug(
            "WS_DIRECT_OUT: user_id=%s event_type=%s sequence=%s channel_hint=%s",
            user_id,
            event_type,
            sequence,
            channel_hint,
        )

        has_active_connections = (
            user_id in self.active_connections
            and len(self.active_connections[user_id]) > 0
        )

        logger.debug(
            f"User {user_id} connection check: in_active_connections={user_id in self.active_connections}, count={len(self.active_connections.get(user_id, set()))}"
        )

        if has_active_connections:
            logger.debug(
                f"User {user_id} has {len(self.active_connections[user_id])} active connections"
            )
            disconnected_connections = set()
            success_count = 0

            for connection in self.active_connections[user_id]:
                try:
                    await connection.send_text(message)
                    logger.debug(
                        f"Successfully sent message to user {user_id}"
                    )
                    success_count += 1
                except Exception as e:
                    logger.error(
                        f"Error sending message to user {user_id}: {e}"
                    )
                    logger.error(f"Exception type: {type(e)}")
                    logger.error(f"Exception details: {str(e)}")
                    disconnected_connections.add(connection)

            for connection in disconnected_connections:
                self.active_connections[user_id].discard(connection)
                logger.debug(
                    f"Removed disconnected connection for user {user_id}"
                )
                try:
                    if hasattr(connection, "client_state"):
                        logger.debug(
                            f"WebSocket client state: {connection.client_state}"
                        )
                    if hasattr(connection, "application_state"):
                        logger.debug(
                            f"WebSocket application state: {connection.application_state}"
                        )
                except Exception as state_error:
                    logger.debug(
                        f"Could not get WebSocket state: {state_error}"
                    )

            if not self.active_connections[user_id]:
                logger.warning(
                    f"User {user_id} has no active connections after cleanup - removing from active_connections"
                )
                del self.active_connections[user_id]
                return False

            return success_count > 0
        else:
            user_exists_in_redis = await self._user_exists_in_redis(user_id)
            if user_exists_in_redis and allow_redis_fallback:
                logger.info(
                    f"User {user_id} not locally connected but exists in Redis - publishing to Redis channel"
                )
                await cache.publish(f"user:{user_id}", message)
                return True
            elif user_exists_in_redis and not allow_redis_fallback:
                logger.debug(
                    f"User {user_id} not locally connected; Redis fallback disabled for this send"
                )
                return False
            else:
                logger.warning(
                    f"User {user_id} not found in active connections or Redis"
                )
                logger.debug(
                    f"Active connections: {list(self.active_connections.keys())}"
                )
                logger.debug(
                    f"Total active connections: {self.get_connection_count()}"
                )
                return False

    async def broadcast_to_channel(self, message: str, channel: str):
        """
        Broadcast a message to all users subscribed to a channel.
        """
        if channel.startswith("dashboard:"):
            await self._send_dashboard(message, channel)
            return
        subscribers = self.channel_subscriptions.get(channel, set())
        subscriber_count = len(subscribers)
        event_type = None
        sequence = None
        payload_keys: List[str] = []
        try:
            parsed = json.loads(message)
            if isinstance(parsed, dict):
                event_type = parsed.get("type")
                sequence = parsed.get("sequence")
                payload_keys = list(parsed.keys())
        except Exception:
            # Keep raw message broadcast behavior even for non-JSON payloads.
            pass

        logger.debug(
            "WS_EVENT_OUT: channel=%s event_type=%s sequence=%s subscribers=%s payload_keys=%s",
            channel,
            event_type,
            sequence,
            subscriber_count,
            payload_keys,
        )

        if subscribers:
            for user_id in subscribers:
                await self.send_personal_message(message, user_id)

    async def broadcast_to_all(self, message: str):
        """
        Broadcast a message to all connected users.
        """
        for user_id in list(self.active_connections.keys()):
            await self.send_personal_message(message, user_id)

    def get_connection_count(self) -> int:
        """
        Get total number of active connections.
        """
        return sum(
            len(connections)
            for connections in self.active_connections.values()
        )

    def get_user_connection_count(self, user_id: str) -> int:
        """
        Get number of connections for a specific user.
        """
        return len(self.active_connections.get(user_id, set()))

    async def _store_user_in_redis(self, user_id: str):
        """
        Store user connection info in Redis.
        """
        try:
            await cache.sadd(self.redis_user_key, user_id)
            await cache.expire(
                self.redis_user_key, 3600
            )  # Expire after 1 hour
            logger.debug(f"Stored user {user_id} in Redis")
        except Exception as e:
            logger.error(f"Failed to store user {user_id} in Redis: {e}")

    async def _remove_user_from_redis(self, user_id: str):
        """
        Remove user connection info from Redis.
        """
        try:
            await cache.srem(self.redis_user_key, user_id)
            logger.debug(f"Removed user {user_id} from Redis")
        except Exception as e:
            logger.error(f"Failed to remove user {user_id} from Redis: {e}")

    async def _user_exists_in_redis(self, user_id: str) -> bool:
        """
        Check if user exists in Redis.
        """
        try:
            exists = await cache.sismember(self.redis_user_key, user_id)
            logger.debug(f"User {user_id} exists in Redis: {exists}")
            return exists
        except Exception as e:
            logger.error(f"Failed to check user {user_id} in Redis: {e}")
            return False

    async def get_redis_users(self) -> Set[str]:
        """
        Get all users stored in Redis.
        """
        try:
            users = await cache.smembers(self.redis_user_key)
            return set(users) if users else set()
        except Exception as e:
            logger.error(f"Failed to get users from Redis: {e}")
            return set()

    async def _queue_message_for_user(self, user_id: str, message_data: dict):
        """
        Queue a message for a user who is currently offline.
        Messages will be delivered when the user reconnects.
        """
        try:
            message_key = f"user_queue:{user_id}"
            message_json = json.dumps(message_data)

            await cache.lpush(message_key, message_json)

            # Set expiration to 24 hours
            await cache.expire(message_key, 86400)

            logger.debug(
                f"Queued message for user {user_id}: {message_data.get('notification_type', 'unknown')}"
            )

        except Exception as e:
            logger.error(f"Error queuing message for user {user_id}: {e}")

    async def _deliver_queued_messages(self, user_id: str):
        """
        Deliver all queued messages to a user who just connected.
        """
        try:
            message_key = f"user_queue:{user_id}"

            queued_messages = await cache.lrange(message_key, 0, -1)

            if queued_messages:
                logger.info(
                    f"Delivering {len(queued_messages)} queued messages to user {user_id}"
                )

                for message_data in queued_messages:
                    try:
                        await self.send_personal_message(
                            json.dumps(message_data), user_id
                        )
                        logger.debug(
                            f"Delivered queued message to user {user_id}: {message_data.get('notification_type', 'unknown')}"
                        )
                    except Exception as e:
                        logger.error(
                            f"Error delivering queued message to user {user_id}: {e}"
                        )

                await cache.delete(message_key)
                logger.info(f"Cleared message queue for user {user_id}")
            else:
                logger.debug(f"No queued messages for user {user_id}")

        except Exception as e:
            logger.error(
                f"Error delivering queued messages to user {user_id}: {e}"
            )

    def get_channel_subscriber_count(self, channel: str) -> int:
        """
        Get number of subscribers for a specific channel.
        """
        return len(self.channel_subscriptions.get(channel, set()))

    def get_user_subscriptions(self, user_id: str) -> List[str]:
        """
        Get list of channels a user is subscribed to.
        """
        return list(self.user_subscriptions.get(user_id, set()))

    async def handle_redis_message(self, channel: str, message_data: dict):
        """
        Handle Redis messages and forward to WebSocket connections based on channel pattern.
        For offline users, messages are queued and delivered when they reconnect.
        """
        try:
            # Ignore Redis loopback from this same process; those messages were
            # already sent directly via local websocket manager.
            origin = message_data.get(self.ORIGIN_FIELD)
            if origin and str(origin) == INSTANCE_ID:
                logger.debug(
                    "Skipping redis loopback message for channel %s from same instance",
                    channel,
                )
                return

            # Internal transport metadata is not part of client payload contract.
            if self.ORIGIN_FIELD in message_data:
                message_data = dict(message_data)
                message_data.pop(self.ORIGIN_FIELD, None)

            if channel.startswith("user:"):
                user_id = channel.split(":", 1)[1]

                success = await self.send_personal_message(
                    json.dumps(message_data),
                    user_id,
                    allow_redis_fallback=False,
                )

                if success:
                    logger.debug(
                        f"Delivered Redis message to online user {user_id}"
                    )
                else:
                    await self._queue_message_for_user(user_id, message_data)
                    logger.debug(
                        f"Queued Redis message for offline user {user_id}"
                    )

            elif channel.startswith("round:"):
                round_id = channel.split(":", 1)[1]

                await self.broadcast_to_channel(
                    json.dumps(message_data), f"round:{round_id}"
                )

                logger.debug(
                    f"Forwarded Redis message to WebSocket for round {round_id}"
                )

            elif channel.startswith("dashboard:"):
                await self.broadcast_to_channel(
                    json.dumps(message_data), channel
                )

                logger.debug(
                    f"Forwarded Redis message to WebSocket for dashboard channel {channel}"
                )

            elif channel.startswith("tournament:"):
                await self.broadcast_to_channel(
                    json.dumps(message_data), channel
                )

                logger.debug(
                    f"Forwarded Redis message to WebSocket for tournament channel {channel}"
                )

            elif channel == "tee_times":
                await self.broadcast_to_channel(
                    json.dumps(message_data), channel
                )

                logger.debug(
                    "Forwarded Redis message to WebSocket for tee time updates"
                )

            elif channel == "global":
                await self.broadcast_to_all(json.dumps(message_data))

                logger.debug(
                    "Forwarded Redis message to all WebSocket connections"
                )

            else:
                logger.warning(f"Unknown channel pattern: {channel}")

        except Exception as e:
            logger.error(
                f"Error handling Redis message from channel {channel}: {e}"
            )


manager = ConnectionManager()
