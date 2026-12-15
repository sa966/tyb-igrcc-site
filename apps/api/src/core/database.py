import asyncio
import contextvars
import json
from contextlib import asynccontextmanager

import asyncpg
from decouple import UndefinedValueError, config
from oguild.logs import Logger
from oguild.response import Error, police

current_connection = contextvars.ContextVar("current_connection", default=None)


def encode_json_param(value):
    """asyncpg encoder for json/jsonb parameters.

    Python objects are serialised; a str is taken to be JSON text that the
    caller already encoded and is passed through unchanged. Many call sites
    (BaseManager.create_data/update_data, raw `$n::jsonb` queries) hand over
    `json.dumps(...)` output; encoding that a second time stored a jsonb
    *string* instead of an object, so `metadata->>'key'` lookups silently
    missed those rows and `metadata || $n::jsonb` merges produced arrays.
    """
    if isinstance(value, (bytes, bytearray)):
        value = value.decode()
    if isinstance(value, str):
        # Only pass through text that is already a JSON object/array; any
        # other str is a plain string value and is encoded as before.
        try:
            parsed = json.loads(value)
        except ValueError:
            return json.dumps(value)
        if isinstance(parsed, (dict, list)):
            return value
        return json.dumps(value)
    return json.dumps(value, default=str)


async def register_json_codecs(conn) -> None:
    """Decode json/jsonb to Python objects; encode via encode_json_param."""
    for type_name in ("json", "jsonb"):
        await conn.set_type_codec(
            type_name,
            schema="pg_catalog",
            encoder=encode_json_param,
            decoder=json.loads,
            format="text",
        )


class Database:
    def __init__(self, database_url=None):
        self.database_url = database_url or self._get_database_url()
        self.logger = Logger("database").get_logger()

    def _get_database_url(self):
        try:
            return config("DATABASE_URL")
        except UndefinedValueError:
            db_user = config("DB_USER")
            db_password = config("DB_PASSWORD")
            db_name = config("DB_NAME")
            db_host = config("DB_HOST")
            db_port = config("DB_PORT")

            password_part = f":{db_password}" if db_password else ""
            return (
                f"postgresql://{db_user}{password_part}@{db_host}:"
                f"{db_port}/{db_name}"
            )

    async def initialize(self, retries=20, delay=20):
        """Initialize the connection pool on startup with retry logic."""
        for attempt in range(1, retries + 1):
            try:

                async def setup_connection(conn):
                    # Ensure UTC timezone
                    await conn.execute("SET timezone = 'UTC'")
                    # Decode JSON/JSONB to Python objects
                    await register_json_codecs(conn)

                self.pool = await asyncpg.create_pool(
                    dsn=self.database_url,
                    min_size=5,
                    max_size=20,
                    timeout=30,
                    setup=setup_connection,
                )
                self.logger.info("Database pool initialized.")
                return
            except asyncpg.CannotConnectNowError as e:
                self.logger.warning(
                    f"[Attempt {attempt}/{retries}]"
                    f"Database not ready yet: {e}"
                )
            except asyncpg.PostgresError as e:
                self.logger.error(
                    f"[Attempt {attempt}/{retries}] Failed to connect: {e}"
                )
            except Exception as e:
                self.logger.error(
                    f"[Attempt {attempt}/{retries}] Unexpected error: {e}"
                )
            await asyncio.sleep(delay)

        self.logger.critical("Database initialization failed after retries.")
        raise RuntimeError(
            "Failed to initialize database connection pool after retries."
        )

    async def close(self):
        """Close the connection pool on shutdown."""
        if self.pool:
            try:
                await asyncio.wait_for(self.pool.close(), timeout=5.0)
                self.logger.info("Database pool closed.")
            except asyncio.TimeoutError:
                self.logger.warning(
                    "Database pool close timed out, forcing close."
                )
                await self.pool.terminate()

    @asynccontextmanager
    async def _get_connection(self):
        connection = None
        try:
            connection = await self.pool.acquire()
            await connection.execute("SET timezone = 'UTC'")
            yield connection
        finally:
            if connection:
                await self.pool.release(connection)

    async def commit(self, query, params=None):
        """Execute a query that modifies data (INSERT, UPDATE, DELETE)."""
        connection = current_connection.get(None)

        if connection is None:
            async with self._get_connection() as connection:
                if connection is None:
                    self.logger.error("Failed to get a database connection.")
                    return None
                return await self._execute_query(connection, query, params)
        else:
            return await self._execute_query(connection, query, params)

    async def _execute_query(self, connection, query, params=None):
        """Helper to execute a query using the given connection."""
        try:
            if "RETURNING" in query.upper():
                result = (
                    await connection.fetch(query, *params)
                    if params
                    else await connection.fetch(query)
                )
                if not result:
                    return None
                result_list = [dict(row) for row in result]
                return result_list if len(result_list) > 1 else result_list[0]
            else:
                if params:
                    await connection.execute(query, *params)
                else:
                    await connection.execute(query)
                return None
        except Exception as e:
            raise Error(str(e)) from e

    async def select(self, query, params=None, format=True):
        """Execute a SELECT query and return results."""
        connection = current_connection.get(None)

        if connection is None:
            async with self._get_connection() as connection:
                if connection is None:
                    self.logger.error("Failed to get a database connection.")
                    return False

                records = (
                    await connection.fetch(query, *params)
                    if params
                    else await connection.fetch(query)
                )
                col_names = records[0].keys() if records else []

                if format:
                    return [dict(record) for record in records]
                return (col_names, [tuple(record) for record in records])
        else:
            records = (
                await connection.fetch(query, *params)
                if params
                else await connection.fetch(query)
            )
            col_names = records[0].keys() if records else []

            if format:
                return [dict(record) for record in records]
            return (col_names, [tuple(record) for record in records])

    @asynccontextmanager
    async def transaction(self):
        """Provide a transactional scope using asyncpg."""
        conn = current_connection.get()
        if conn is not None:
            yield conn
            return

        async with self.pool.acquire() as connection:
            transaction = connection.transaction()
            await transaction.start()
            token = current_connection.set(connection)
            try:
                yield connection
                await transaction.commit()
            except Exception as e:
                await transaction.rollback()
                raise e
            finally:
                current_connection.reset(token)


database = Database()
