import asyncio
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Dict, Optional
from uuid import UUID

import redis.asyncio as redis
from decouple import config
from oguild.log import Logger

from src.core.runtime import INSTANCE_ID

logger = Logger("pubsub").get_logger()


class RedisPubSubService:
    """
    Redis pub/sub service for handling real-time notifications.
    """
    ORIGIN_FIELD = "__ws_origin_instance_id"

    def __init__(self):
        redis_host = config("REDIS_HOST", default="localhost")
        redis_port = config("REDIS_PORT", default="6379")
        redis_password = config("REDIS_PASSWORD", default="")

        if redis_password:
            self.redis_url = (
                f"redis://:{redis_password}@{redis_host}:{redis_port}"
            )
        else:
            self.redis_url = f"redis://{redis_host}:{redis_port}"

        self.redis_password = redis_password
        self.pub_client: Optional[redis.Redis] = None
        self.sub_client: Optional[redis.Redis] = None
        self.pubsub: Optional[redis.client.PubSub] = None
        self.message_handlers: Dict[str, Callable] = {}
        self.is_running = False

    async def connect(self):
        """
        Establish Redis connections for pub/sub.
        """
        max_attempts = 5
        delay_seconds = 1
        last_error = None

        for attempt in range(1, max_attempts + 1):
            try:
                self.pub_client = redis.from_url(
                    self.redis_url,
                    password=(
                        self.redis_password if self.redis_password else None
                    ),
                    decode_responses=True,
                )

                self.sub_client = redis.from_url(
                    self.redis_url,
                    password=(
                        self.redis_password if self.redis_password else None
                    ),
                    decode_responses=True,
                )

                await self.pub_client.ping()
                await self.sub_client.ping()

                logger.info("Redis pub/sub connections established successfully")
                return
            except Exception as e:
                last_error = e
                self.pub_client = None
                self.sub_client = None
                if attempt < max_attempts:
                    logger.warning(
                        "Redis pub/sub connection attempt %s/%s failed: %s",
                        attempt,
                        max_attempts,
                        e,
                    )
                    await asyncio.sleep(delay_seconds)

        logger.warning(f"Failed to connect to Redis: {last_error}")
        logger.warning("Redis pub/sub features will be disabled")

    async def disconnect(self):
        """
        Close Redis connections.
        """
        try:
            if self.pubsub:
                await self.pubsub.close()
            if self.sub_client:
                await self.sub_client.close()
            if self.pub_client:
                await self.pub_client.close()

            self.is_running = False
            logger.info("Redis pub/sub connections closed")

        except Exception as e:
            logger.error(f"Error closing Redis connections: {e}")

    async def publish_message(self, channel: str, message: Dict[str, Any]):
        """
        Publish a message to a Redis channel.
        Handles serialization of Decimal, UUID, and other non-JSON-serializable types.
        """
        try:
            if not self.pub_client:
                logger.warning(
                    f"Cannot publish to Redis channel {channel}: Redis not connected"
                )
                return

            # Tag messages with origin instance to avoid same-instance loopback
            # duplicates when websocket broadcasts locally and via Redis.
            if isinstance(message, dict) and self.ORIGIN_FIELD not in message:
                message = {**message, self.ORIGIN_FIELD: INSTANCE_ID}

            # Serialize message to handle Decimal, UUID, and other non-JSON types
            serialized_message = self._serialize_for_json(message)
            message_json = json.dumps(serialized_message, default=str)
            await self.pub_client.publish(channel, message_json)
            logger.debug(f"Published message to channel {channel}: {serialized_message}")

        except Exception as e:
            logger.error(f"Error publishing message to channel {channel}: {e}")

    def _serialize_for_json(self, obj: Any) -> Any:
        """
        Recursively serialize objects for JSON encoding.
        Handles Decimal, UUID, datetime, and other non-serializable types.
        """
        if obj is None:
            return None
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, Decimal):
            return float(obj)
        elif isinstance(obj, UUID):
            return str(obj)
        elif isinstance(obj, (datetime, date)):
            return obj.isoformat()
        elif isinstance(obj, dict):
            return {key: self._serialize_for_json(value) for key, value in obj.items()}
        elif isinstance(obj, (list, tuple)):
            return [self._serialize_for_json(item) for item in obj]
        else:
            return str(obj)

    async def subscribe_to_channel(
        self, channel: str, handler: Callable[[str, Dict[str, Any]], None]
    ):
        """
        Subscribe to a Redis channel with a message handler.
        """
        try:
            if not self.sub_client:
                logger.warning(
                    f"Cannot subscribe to Redis channel {channel}: Redis not connected"
                )
                return

            if not self.pubsub:
                self.pubsub = self.sub_client.pubsub()

            self.message_handlers[channel] = handler

            await self.pubsub.subscribe(channel)
            logger.info(f"Subscribed to Redis channel: {channel}")

        except Exception as e:
            logger.error(f"Error subscribing to channel {channel}: {e}")

    async def subscribe_to_pattern(
        self, pattern: str, handler: Callable[[str, Dict[str, Any]], None]
    ):
        """
        Subscribe to Redis channels matching a pattern with a message handler.
        """
        try:
            if not self.sub_client:
                logger.warning(
                    f"Cannot subscribe to Redis pattern {pattern}: Redis not connected"
                )
                return

            if not self.pubsub:
                self.pubsub = self.sub_client.pubsub()

            self.message_handlers[pattern] = handler

            await self.pubsub.psubscribe(pattern)
            logger.info(f"Subscribed to Redis pattern: {pattern}")

        except Exception as e:
            logger.error(f"Error subscribing to pattern {pattern}: {e}")

    async def unsubscribe_from_channel(self, channel: str):
        """
        Unsubscribe from a Redis channel.
        """
        try:
            if self.pubsub:
                await self.pubsub.unsubscribe(channel)

            if channel in self.message_handlers:
                del self.message_handlers[channel]

            logger.info(f"Unsubscribed from Redis channel: {channel}")

        except Exception as e:
            logger.error(f"Error unsubscribing from channel {channel}: {e}")

    async def start_listening(self):
        """
        Start listening for Redis messages and process them.
        """
        self.is_running = True
        logger.info("Started listening for Redis messages")

        while self.is_running:
            try:
                if not self.sub_client:
                    await self.connect()
                if not self.sub_client:
                    await asyncio.sleep(1)
                    continue

                if not self.pubsub:
                    self.pubsub = self.sub_client.pubsub()
                    for key in self.message_handlers.keys():
                        if key.endswith("*"):
                            await self.pubsub.psubscribe(key)
                        else:
                            await self.pubsub.subscribe(key)

                async for message in self.pubsub.listen():
                    if not self.is_running:
                        break

                    if message["type"] in ["message", "pmessage"]:
                        channel = message["channel"]
                        data = message["data"]

                        try:
                            # Parse JSON message
                            message_data = json.loads(data)

                            # Find handler for this channel (exact match or pattern match)
                            handler = None
                            for (
                                pattern,
                                registered_handler,
                            ) in self.message_handlers.items():
                                if channel == pattern or (
                                    pattern.endswith("*")
                                    and channel.startswith(pattern[:-1])
                                ):
                                    handler = registered_handler
                                    break

                            if handler:
                                await handler(channel, message_data)
                            else:
                                logger.warning(
                                    f"No handler registered for channel: {channel}"
                                )

                        except json.JSONDecodeError as e:
                            logger.error(
                                f"Failed to parse JSON message from channel {channel}: {e}"
                            )
                        except Exception as e:
                            logger.error(
                                f"Error processing message from channel {channel}: {e}"
                            )

            except Exception as e:
                logger.error(f"Error in Redis message listener: {e}")
                try:
                    if self.pubsub:
                        await self.pubsub.close()
                except Exception:
                    pass
                try:
                    if self.sub_client:
                        await self.sub_client.close()
                except Exception:
                    pass
                try:
                    if self.pub_client:
                        await self.pub_client.close()
                except Exception:
                    pass
                self.pubsub = None
                self.sub_client = None
                self.pub_client = None
                await asyncio.sleep(1)

        logger.info("Stopped listening for Redis messages")

    async def stop_listening(self):
        """
        Stop listening for Redis messages.
        """
        self.is_running = False
        if self.pubsub:
            await self.pubsub.close()
            self.pubsub = None

    async def publish_user_notification(
        self, user_id: str, notification: Dict[str, Any]
    ):
        """
        Publish a notification for a specific user.
        """
        channel = f"user:{user_id}"
        await self.publish_message(channel, notification)

    async def publish_round_notification(
        self, round_id: str, notification: Dict[str, Any]
    ):
        """
        Publish a notification for a specific round.
        """
        channel = f"round:{round_id}"
        await self.publish_message(channel, notification)

    async def publish_global_notification(self, notification: Dict[str, Any]):
        """
        Publish a global notification.
        """
        channel = "global"
        await self.publish_message(channel, notification)

    async def publish_connection_notification(
        self, user_id: str, notification: Dict[str, Any]
    ):
        """
        Publish a connection-related notification.
        """
        channel = f"connections:{user_id}"
        await self.publish_message(channel, notification)


redis_pubsub = RedisPubSubService()
