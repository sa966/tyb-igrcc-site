import json
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union

import redis.asyncio as redis
from decouple import config
from oguild.log import Logger

logger = Logger("cache").get_logger()


class CacheService:
    """
    Redis service for data storage, caching, and session management.
    """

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
        self.client: Optional[redis.Redis] = None

    async def connect(self):
        """
        Establish Redis connection for storage.
        """
        max_attempts = 5
        delay_seconds = 1
        last_error = None

        for attempt in range(1, max_attempts + 1):
            try:
                self.client = redis.from_url(
                    self.redis_url,
                    password=(
                        self.redis_password if self.redis_password else None
                    ),
                    decode_responses=True,
                )
                await self.client.ping()
                logger.info("Redis cache connection established successfully")
                return
            except Exception as e:
                last_error = e
                self.client = None
                if attempt < max_attempts:
                    logger.warning(
                        "Redis cache connection attempt %s/%s failed: %s",
                        attempt,
                        max_attempts,
                        e,
                    )
                    await asyncio.sleep(delay_seconds)

        logger.warning(f"Failed to connect to Redis cache: {last_error}")
        logger.warning("Redis cache features will be disabled")

    async def disconnect(self):
        """
        Close Redis connection.
        """
        try:
            if self.client:
                await self.client.close()
            logger.info("Redis cache connection closed")
        except Exception as e:
            logger.error(f"Error closing Redis cache connection: {e}")

    async def set(
        self, key: str, value: Any, expire: Optional[int] = None
    ) -> bool:
        """
        Set a key-value pair in Redis.
        """
        try:
            if not self.client:
                logger.warning("Cannot set Redis key: Redis not connected")
                return False

            if isinstance(value, str):
                serialized_value = value
            else:
                serialized_value = json.dumps(value)

            if expire:
                await self.client.setex(key, expire, serialized_value)
            else:
                await self.client.set(key, serialized_value)

            logger.debug(f"Set Redis key: {key}")
            return True

        except Exception as e:
            logger.error(f"Error setting Redis key {key}: {e}")
            return False

    async def get(self, key: str, default: Any = None) -> Any:
        """
        Get a value from Redis.
        """
        try:
            if not self.client:
                logger.warning("Cannot get Redis key: Redis not connected")
                return default

            value = await self.client.get(key)
            if value is None:
                return default

            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value

        except Exception as e:
            logger.error(f"Error getting Redis key {key}: {e}")
            return default

    async def delete(self, key: str) -> bool:
        """
        Delete a key from Redis.
        """
        try:
            if not self.client:
                logger.warning("Cannot delete Redis key: Redis not connected")
                return False

            result = await self.client.delete(key)
            logger.debug(f"Deleted Redis key: {key}")
            return bool(result)

        except Exception as e:
            logger.error(f"Error deleting Redis key {key}: {e}")
            return False

    async def exists(self, key: str) -> bool:
        """
        Check if a key exists in Redis.
        """
        try:
            if not self.client:
                return False

            result = await self.client.exists(key)
            return bool(result)

        except Exception as e:
            logger.error(f"Error checking Redis key {key}: {e}")
            return False

    async def hset(self, key: str, field: str, value: Any) -> bool:
        """
        Set a field in a Redis hash.
        """
        try:
            if not self.client:
                logger.warning(
                    "Cannot set Redis hash field: Redis not connected"
                )
                return False

            if isinstance(value, str):
                serialized_value = value
            else:
                serialized_value = json.dumps(value)

            await self.client.hset(key, field, serialized_value)
            logger.debug(f"Set Redis hash field: {key}.{field}")
            return True

        except Exception as e:
            logger.error(f"Error setting Redis hash field {key}.{field}: {e}")
            return False

    async def hget(self, key: str, field: str, default: Any = None) -> Any:
        """
        Get a field from a Redis hash.
        """
        try:
            if not self.client:
                return default

            value = await self.client.hget(key, field)
            if value is None:
                return default

            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value

        except Exception as e:
            logger.error(f"Error getting Redis hash field {key}.{field}: {e}")
            return default

    async def hgetall(self, key: str) -> Dict[str, Any]:
        """
        Get all fields from a Redis hash.
        """
        try:
            if not self.client:
                return {}

            hash_data = await self.client.hgetall(key)
            result = {}

            for field, value in hash_data.items():
                try:
                    result[field] = json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    result[field] = value

            return result

        except Exception as e:
            logger.error(f"Error getting Redis hash {key}: {e}")
            return {}

    async def lpush(self, key: str, *values: Any) -> bool:
        """
        Push values to the left of a Redis list.
        """
        try:
            if not self.client:
                logger.warning(
                    "Cannot push to Redis list: Redis not connected"
                )
                return False

            serialized_values = []
            for value in values:
                if isinstance(value, str):
                    serialized_values.append(value)
                else:
                    serialized_values.append(json.dumps(value))

            await self.client.lpush(key, *serialized_values)
            logger.debug(f"Pushed to Redis list: {key}")
            return True

        except Exception as e:
            logger.error(f"Error pushing to Redis list {key}: {e}")
            return False

    async def rpop(self, key: str, default: Any = None) -> Any:
        """
        Pop a value from the right of a Redis list.
        """
        try:
            if not self.client:
                return default

            value = await self.client.rpop(key)
            if value is None:
                return default

            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value

        except Exception as e:
            logger.error(f"Error popping from Redis list {key}: {e}")
            return default

    async def lrange(self, key: str, start: int, end: int) -> List[Any]:
        """
        Get a range of elements from a Redis list.
        """
        try:
            if not self.client:
                return []

            values = await self.client.lrange(key, start, end)
            result = []

            for value in values:
                try:
                    result.append(json.loads(value))
                except (json.JSONDecodeError, TypeError):
                    result.append(value)

            return result

        except Exception as e:
            logger.error(f"Error getting range from Redis list {key}: {e}")
            return []

    async def sadd(self, key: str, *values: Any) -> bool:
        """
        Add values to a Redis set.
        """
        try:
            if not self.client:
                logger.warning("Cannot add to Redis set: Redis not connected")
                return False

            serialized_values = []
            for value in values:
                if isinstance(value, str):
                    serialized_values.append(value)
                else:
                    serialized_values.append(json.dumps(value))

            await self.client.sadd(key, *serialized_values)
            logger.debug(f"Added to Redis set: {key}")
            return True

        except Exception as e:
            logger.error(f"Error adding to Redis set {key}: {e}")
            return False

    async def srem(self, key: str, *values: Any) -> bool:
        """
        Remove values from a Redis set.
        """
        try:
            if not self.client:
                logger.warning("Cannot remove from Redis set: Redis not connected")
                return False

            serialized_values = []
            for value in values:
                if isinstance(value, (dict, list)):
                    serialized_values.append(json.dumps(value))
                else:
                    serialized_values.append(str(value))

            await self.client.srem(key, *serialized_values)
            logger.debug(f"Removed from Redis set: {key}")
            return True

        except Exception as e:
            logger.error(f"Error removing from Redis set {key}: {e}")
            return False

    async def sismember(self, key: str, value: Any) -> bool:
        """
        Check if value is a member of a Redis set.
        """
        try:
            if not self.client:
                logger.warning("Cannot check Redis set membership: Redis not connected")
                return False

            if isinstance(value, (dict, list)):
                serialized_value = json.dumps(value)
            else:
                serialized_value = str(value)

            result = await self.client.sismember(key, serialized_value)
            return bool(result)

        except Exception as e:
            logger.error(f"Error checking Redis set membership {key}: {e}")
            return False

    async def smembers(self, key: str) -> List[Any]:
        """
        Get all members of a Redis set.
        """
        try:
            if not self.client:
                return []

            members = await self.client.smembers(key)
            result = []

            for member in members:
                try:
                    result.append(json.loads(member))
                except (json.JSONDecodeError, TypeError):
                    result.append(member)

            return list(result)

        except Exception as e:
            logger.error(f"Error getting Redis set members {key}: {e}")
            return []

    async def expire(self, key: str, seconds: int) -> bool:
        """
        Set expiration time for a key.
        """
        try:
            if not self.client:
                return False

            result = await self.client.expire(key, seconds)
            return bool(result)

        except Exception as e:
            logger.error(f"Error setting expiration for Redis key {key}: {e}")
            return False

    async def incr(self, key: str, amount: int = 1) -> int:
        """
        Increment integer value for a key.
        """
        try:
            if not self.client:
                return 0
            return int(await self.client.incr(key, amount))
        except Exception as e:
            logger.error(f"Error incrementing Redis key {key}: {e}")
            return 0

    async def ttl(self, key: str) -> int:
        """
        Get time to live for a key.
        """
        try:
            if not self.client:
                return -2

            return await self.client.ttl(key)

        except Exception as e:
            logger.error(f"Error getting TTL for Redis key {key}: {e}")
            return -2

    async def keys(self, pattern: str = "*") -> List[str]:
        """
        Get keys matching a pattern.
        """
        try:
            if not self.client:
                return []

            return await self.client.keys(pattern)

        except Exception as e:
            logger.error(
                f"Error getting Redis keys with pattern {pattern}: {e}"
            )
            return []

    async def cache_set(self, key: str, value: Any, ttl: int = 3600) -> bool:
        """
        Set a cache value with TTL.
        """
        return await self.set(key, value, expire=ttl)

    async def cache_get(self, key: str, default: Any = None) -> Any:
        """
        Get a cached value.
        """
        return await self.get(key, default)

    async def cache_delete(self, key: str) -> bool:
        """
        Delete a cached value.
        """
        return await self.delete(key)

    # Session management

    async def set_session(
        self, session_id: str, data: Dict[str, Any], ttl: int = 86400
    ) -> bool:
        """
        Set session data.
        """
        return await self.set(f"session:{session_id}", data, expire=ttl)

    async def get_session(self, session_id: str) -> Dict[str, Any]:
        """
        Get session data.
        """
        return await self.get(f"session:{session_id}", {})

    async def publish(self, channel: str, message: str) -> bool:
        """
        Publish a message to a Redis channel.
        """
        try:
            if not self.client:
                logger.warning("Redis client not connected, cannot publish message")
                return False
            
            await self.client.publish(channel, message)
            logger.debug(f"Published message to channel {channel}")
            return True
        except Exception as e:
            logger.error(f"Error publishing to Redis channel {channel}: {e}")
            return False


cache = CacheService()
