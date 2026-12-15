import json
import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Union

from oguild.logs import logger
from oguild.response import Error, police

from src import Database, database, logger
from src.utils.filter import filter_null_fields, filter_valid_fields
from src.utils.sanitizer import parse_datetime

_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class BaseManager:

    DEFAULT_REFERENCE_MAP: Dict[str, Dict[str, Any]] = {
        "account_id": {
            "table": "accounts",
            "columns": [
                "id",
                "email",
                "username",
                "first_name",
                "last_name",
                "profile_image_url",
                "account_type",
                "is_active",
                "is_verified",
            ],
            "alias": "account",
        },
        "created_by": {
            "table": "accounts",
            "columns": [
                "id",
                "email",
                "username",
                "first_name",
                "last_name",
                "profile_image_url",
                "account_type",
            ],
            "alias": "created_by_account",
        },
        "updated_by": {
            "table": "accounts",
            "columns": [
                "id",
                "email",
                "username",
                "first_name",
                "last_name",
                "profile_image_url",
                "account_type",
            ],
            "alias": "updated_by_account",
        },
        "gateway_id": {
            "table": "payment_gateways",
            "columns": ["id", "name", "description", "is_active"],
            "alias": "gateway",
        },
        "payment_gateway_id": {
            "table": "payment_gateways",
            "columns": ["id", "name", "description", "is_active"],
            "alias": "payment_gateway",
        },
        "payment_id": {
            "table": "payments",
            "columns": [
                "id",
                "reference",
                "amount",
                "currency",
                "status",
                "paid_at",
                "gateway_id",
                "metadata",
                "created_at",
            ],
            "alias": "payment",
        },
        "tee_time_id": {
            "table": "tee_times",
            "columns": [
                "id",
                "tee_date",
                "tee_time",
                "name",
                "category",
                "duration_minutes",
                "time_slot",
                "max_players",
                "current_players",
                "member_base_price",
                "non_member_base_price",
                "discount_percentage",
                "final_price",
                "is_available",
                "is_cancelled",
                "is_system_generated",
                "is_manual_override",
                "notes",
                "created_at",
                "updated_at",
            ],
            "alias": "tee_time",
        },
        "tee_time_booking_id": {
            "table": "tee_time_bookings",
            "columns": [
                "id",
                "tee_time_id",
                "account_id",
                "booking_reference",
                "booking_status",
                "players_count",
                "total_price",
                "price_per_player",
                "payment_id",
                "special_requests",
                "created_at",
            ],
            "alias": "tee_time_booking",
        },
        "round_id": {
            "table": "rounds",
            "columns": [
                "id",
                "name",
                "type",
                "game_format_id",
                "start_date",
                "start_time",
                "hole_type",
                "hole_count",
                "is_complete",
                "created_by",
                "created_at",
            ],
            "alias": "round",
        },
        "game_format_id": {
            "table": "game_formats",
            "columns": [
                "id",
                "name",
                "description",
                "format_type",
                "max_players",
                "scoring_type",
                "handicapping",
            ],
            "alias": "game_format",
        },
        "membership_plan_id": {
            "table": "membership_plans",
            "columns": [
                "id",
                "plan_name",
                "membership_type",
                "duration_months",
                "base_price",
                "final_price",
                "discount_percentage",
                "benefits",
                "restrictions",
            ],
            "alias": "membership_plan",
        },
        "tournament_id": {
            "table": "tournaments",
            "columns": [
                "id",
                "name",
                "tournament_code",
                "tournament_type",
                "format",
                "status",
                "start_date",
                "end_date",
                "is_active",
            ],
            "alias": "tournament",
        },
        "tee_box_id": {
            "table": "tee_boxes",
            "columns": [
                "id",
                "name",
                "color",
                "meters_total",
                "is_default",
            ],
            "alias": "tee_box",
        },
        "hole_id": {
            "table": "holes",
            "columns": [
                "id",
                "name",
                "hole_number",
                "par",
                "stroke_index",
            ],
            "alias": "hole",
        },
        "club_id": {
            "table": "clubs",
            "columns": [
                "id",
                "name",
                "description",
                "location",
                "website_url",
                "contact_email",
                "contact_phone",
            ],
            "alias": "club",
        },
        "team_id": {
            "table": "tournament_teams",
            "columns": ["id", "team_name", "status", "tournament_id"],
            "alias": "team",
        },
        "payment_account_id": {
            "table": "payment_accounts",
            "columns": [
                "id",
                "account_name",
                "account_number",
                "bank_name",
                "is_active",
            ],
            "alias": "payment_account",
        },
        "payment_type_id": {
            "table": "payment_types",
            "columns": [
                "id",
                "name",
                "code",
                "description",
                "is_active",
            ],
            "alias": "payment_type",
        },
    }

    def __init__(self, db: Database = database):
        self.db = db

    @staticmethod
    def _assert_safe_identifier(name: str, label: str = "identifier") -> str:
        """
        Every method below builds raw SQL by interpolating a table/column
        name directly into the query string (table names can't be bind
        parameters). The generic /{collection}/ admin endpoints pass the
        table name, and `get_data`'s filters pass column names, straight
        from the URL -- so without this check, a crafted collection name or
        filter key is a direct SQL injection vector. Every such name must
        pass through here before it touches a query string.
        """
        if not isinstance(name, str) or not _SAFE_IDENTIFIER_RE.match(name):
            raise Error(f"Invalid {label}: '{name}'", 400)
        return name

    async def record_exists(
        self,
        table: str,
        value: Any,
        column: str = "id",
        db: Optional[Database] = None,
    ) -> bool:
        """
        Check if a record exists in a table.
        """
        self._assert_safe_identifier(table, "table name")
        self._assert_safe_identifier(column, "column name")
        db = db or self.db
        query = f"SELECT EXISTS (SELECT 1 FROM {table} WHERE {column} = $1)"
        result = await db.select(query, (value,), format=False)
        if not result:
            return False
        return result[1][0][0]

    async def create_data(
        self,
        table: str,
        data,
        returning: list = ["*"],
        on_conflict: Union[bool, str] = False,
    ):
        """
        Create new records in the database in bulk.
        """

        self._assert_safe_identifier(table, "table name")

        try:
            logger.debug(f"Creating data in {table}")

            data = filter_null_fields(data)

            if not isinstance(data, list):
                data = [data]

            allowed_fields = await self._get_table_columns(table)
            column_types = await self._get_table_column_types(table)

            for record in data:
                record["created_at"] = datetime.now(timezone.utc)

                for field, value in list(record.items()):
                    if isinstance(value, str) and (
                        field.endswith("_at")
                        or field.endswith("_date")
                        or field.endswith("_time")
                        or field
                        in [
                            "created_at",
                            "updated_at",
                            "tee_time",
                            "booking_date",
                            "cancelled_at",
                            "paid_at",
                        ]
                    ):
                        try:
                            record[field] = parse_datetime(value)
                        except (ValueError, TypeError):
                            pass
                    if isinstance(value, (dict, list)):
                        col_type = column_types.get(field)
                        if col_type and col_type.lower() in {"json", "jsonb"}:
                            record[field] = json.dumps(value)

            filtered_data = [
                filter_valid_fields(record, allowed_fields) for record in data
            ]

            if not filtered_data:
                raise Error(msg="No valid data to insert.", code=400)

            columns = ", ".join(filtered_data[0].keys())
            num_columns = len(filtered_data[0].keys())

            # Batch size: aim for ~2000 parameters max to stay well under limit
            # With typical columns (10-15), this means ~130-200 records per batch
            BATCH_SIZE = min(200, len(filtered_data))

            if returning is None:
                if allowed_fields:
                    first_column = list(allowed_fields)[0]
                    returning = [first_column]
                else:
                    returning = []

            returning_clause = (
                f"RETURNING {', '.join(returning)}" if returning else ""
            )

            if on_conflict:
                if isinstance(on_conflict, str):
                    conflict_target = on_conflict
                    update_fields = [
                        f"{col} = EXCLUDED.{col}"
                        for col in filtered_data[0].keys()
                        if col not in ("created_at", conflict_target)
                    ]
                    set_clause = ", ".join(update_fields)

                    conflict_clause = (
                        f"ON CONFLICT ({conflict_target}) "
                        f"DO UPDATE SET {set_clause}"
                    )
                else:
                    conflict_clause = "ON CONFLICT DO NOTHING"
            else:
                conflict_clause = ""

            all_responses = []

            for batch_start in range(0, len(filtered_data), BATCH_SIZE):
                batch_end = batch_start + BATCH_SIZE
                batch = filtered_data[batch_start:batch_end]

                placeholders = []
                for i in range(len(batch)):
                    offset = i * num_columns
                    placeholder_values = [
                        f"${offset + j + 1}" for j in range(num_columns)
                    ]
                    placeholders.append(f"({', '.join(placeholder_values)})")

                values_placeholder = ", ".join(placeholders)

                values = [
                    value for record in batch for value in record.values()
                ]

                query = f"""
                    INSERT INTO {table} ({columns})
                    VALUES {values_placeholder}
                    {conflict_clause}
                    {returning_clause}
                """

                response = await self.db.commit(query, values)
                if response:
                    if isinstance(response, list):
                        all_responses.extend(response)
                    else:
                        all_responses.append(response)

            if len(data) >= 1 and all_responses:
                return (
                    all_responses
                    if len(all_responses) > 1
                    else (all_responses[0] if all_responses else None)
                )
            else:
                logger.info(
                    f"No new record inserted for {table}. Possible conflict."
                )
                return None
        except Exception as e:
            logger.error(f"Error creating data in {table}: {e}")

            error_message = str(e)
            if (
                "duplicate key value violates unique constraint"
                in error_message
            ):
                if "username" in error_message:
                    raise Error(
                        "Username already exists. Please choose a different username.",
                        409,
                    )
                elif "email" in error_message:
                    raise Error(
                        "Email address is already registered. Please use a different email.",
                        409,
                    )
                elif "phone" in error_message:
                    raise Error(
                        "Phone number is already registered. Please use a different phone number.",
                        409,
                    )
                else:
                    raise Error(
                        "A record with this information already exists.", 409
                    )
            elif "foreign key constraint" in error_message:
                raise Error("Referenced record does not exist.", 400)
            elif "not null constraint" in error_message:
                raise Error("Required field is missing.", 400)
            elif "check constraint" in error_message:
                raise Error("Invalid data provided.", 400)
            else:
                raise Error(f"Failed to create {table} record.", 500)

    @police
    async def update_data(
        self,
        table: str,
        record_value: Any,
        data: Dict[str, Any],
        record_field: str = "id",
        returning: Optional[List[str]] = None,
    ):
        """
        Update a record in the database by default using `id`,
        or any specified field.
        """

        self._assert_safe_identifier(table, "table name")
        self._assert_safe_identifier(record_field, "field name")

        logger.debug(f"Updating {table} record {record_value} with {data}")

        # await self._verify_record(table, record_value, record_field)
        data["updated_at"] = datetime.now(timezone.utc)

        allowed_fields = await self._get_table_columns(table)
        column_types = await self._get_table_column_types(table)

        for field, value in list(data.items()):
            if isinstance(value, (dict, list)):
                col_type = (column_types.get(field) or "").lower()
                if col_type in {"json", "jsonb"}:
                    data[field] = json.dumps(value)

            if isinstance(value, str):
                col_type = (column_types.get(field) or "").lower()
                try:
                    parsed = None
                    if col_type == "date":
                        parsed = parse_datetime(value)
                        parsed = (
                            parsed.date()
                            if hasattr(parsed, "date")
                            else parsed
                        )
                    elif col_type in {
                        "timestamptz",
                        "timestamp with time zone",
                        "timestamp without time zone",
                        "timestamp",
                    }:
                        parsed = parse_datetime(value)
                        if not hasattr(parsed, "hour"):
                            parsed = datetime.combine(
                                parsed, datetime.min.time()
                            )
                    elif col_type == "time":
                        parsed = parse_datetime(value)
                        parsed = (
                            parsed.time()
                            if hasattr(parsed, "time")
                            else parsed
                        )
                    elif (
                        field.endswith("_at")
                        or field.endswith("_date")
                        or field.endswith("_time")
                    ):
                        parsed = parse_datetime(value)
                    else:
                        if (
                            len(value) == 10
                            and value[4] == "-"
                            and value[7] == "-"
                        ):
                            parsed = parse_datetime(value)
                            parsed = (
                                parsed.date()
                                if hasattr(parsed, "date")
                                else parsed
                            )

                    if parsed is not None:
                        data[field] = parsed
                except (ValueError, TypeError):
                    pass

        try:
            filtered_data = filter_valid_fields(data, allowed_fields)

            set_values = ", ".join(
                f"{key}=${i + 2}" for i, key in enumerate(filtered_data.keys())
            )

            # Build returning clause
            if returning:
                returning_clause = f"RETURNING {', '.join(returning)}"
            else:
                returning_clause = f"RETURNING {record_field} AS id"

            query = f"""
                UPDATE {table}
                SET {set_values}
                WHERE {record_field} = $1
                {returning_clause}
            """
        except Error as e:
            raise e

        except Exception as e:
            logger.error(f"Error updating {table} record: {e}")

            error_message = str(e)
            if (
                "duplicate key value violates unique constraint"
                in error_message
            ):
                if "username" in error_message:
                    raise Error(
                        "Username already exists. Please choose a different username.",
                        409,
                    )
                elif "email" in error_message:
                    raise Error(
                        "Email address is already registered. Please use a different email.",
                        409,
                    )
                elif "phone" in error_message:
                    raise Error(
                        "Phone number is already registered. Please use a different phone number.",
                        409,
                    )
                else:
                    raise Error(
                        "A record with this information already exists.", 409
                    )
            elif "foreign key constraint" in error_message:
                raise Error("Referenced record does not exist.", 400)
            elif "not null constraint" in error_message:
                raise Error("Required field is missing.", 400)
            elif "check constraint" in error_message:
                raise Error("Invalid data provided.", 400)
            else:
                raise Error(f"Failed to update {table} record.", 500)

        response = await self.db.commit(
            query, [record_value] + list(filtered_data.values())
        )

        return response


    async def delete_data(
        self, table, record_ids: list, primary_key: str = "id"
    ):
        """
        Delete multiple records from the database.
        """

        self._assert_safe_identifier(table, "table name")
        self._assert_safe_identifier(primary_key, "field name")

        logger.debug(f"Deleting records {record_ids} from {table}")

        if not isinstance(record_ids, list):
            record_ids = [record_ids]
        try:
            if not record_ids:
                return False

            placeholders = ", ".join(
                f"${i + 1}" for i in range(len(record_ids))
            )
            query = (
                f"DELETE FROM {table} WHERE {primary_key} IN ({placeholders})"
            )

            await self.db.commit(query, tuple(record_ids))
            return True
        except Error as e:
            raise e
        except Exception as e:
            logger.error(f"Error deleting {table} records: {e}")

            error_message = str(e)
            if "foreign key constraint" in error_message:
                raise Error(
                    "Cannot delete this record because it is referenced by other records.",
                    400,
                )
            elif "not null constraint" in error_message:
                raise Error("Cannot delete required record.", 400)
            else:
                raise Error(f"Failed to delete {table} records.", 500)

    def get_reference_map(self) -> Dict[str, Dict[str, Any]]:
        """
        Returns the reference map for enriching responses.
        Override in subclasses to extend or modify default mappings.
        """
        return self.DEFAULT_REFERENCE_MAP

    async def enrich_references(
        self,
        data: Any,
        reference_map: Optional[Dict[str, Dict[str, Any]]] = None,
        cache: Optional[
            Dict[Tuple[str, str, Tuple[str, ...]], Optional[Dict[str, Any]]]
        ] = None,
        visited: Optional[set] = None,
        depth: int = 0,
        max_depth: int = 4,
    ) -> Any:
        if data is None:
            return data

        if reference_map is None:
            reference_map = self.get_reference_map()

        if cache is None:
            cache = {}

        if visited is None:
            visited = set()

        if depth > max_depth:
            return data

        if isinstance(data, list):
            enriched_list = []
            for item in data:
                if isinstance(item, dict):
                    enriched_list.append(
                        await self.enrich_references(
                            item,
                            reference_map=reference_map,
                            cache=cache,
                            visited=visited,
                            depth=depth + 1,
                            max_depth=max_depth,
                        )
                    )
                else:
                    enriched_list.append(item)
            return enriched_list

        if not isinstance(data, dict):
            return data

        enriched_record = {}
        for key, value in data.items():
            if isinstance(value, dict):
                enriched_record[key] = await self.enrich_references(
                    value,
                    reference_map=reference_map,
                    cache=cache,
                    visited=visited,
                    depth=depth + 1,
                    max_depth=max_depth,
                )
                continue
            if isinstance(value, list):
                enriched_record[key] = await self.enrich_references(
                    value,
                    reference_map=reference_map,
                    cache=cache,
                    visited=visited,
                    depth=depth + 1,
                    max_depth=max_depth,
                )
                continue

            enriched_record[key] = value

            if key in reference_map and value:
                ref_info = reference_map[key]
                alias = ref_info.get("alias") or (
                    key[:-3] if key.endswith("_id") else f"{key}_details"
                )
                ref_table = ref_info["table"]
                columns: Optional[List[str]] = ref_info.get("columns")

                cache_key = (
                    ref_table,
                    str(value),
                    tuple(columns) if columns else (),
                )

                visited_key = (alias, str(value))
                if visited_key in visited:
                    continue

                if cache_key not in cache:
                    fetched = await self.get_data(
                        ref_table,
                        filters={"id": value},
                        columns=columns,
                        enrich=False,
                    )
                    if fetched and isinstance(fetched, dict):
                        cache[cache_key] = deepcopy(fetched)
                    else:
                        cache[cache_key] = None

                if cache.get(cache_key):
                    visited.add(visited_key)
                    enriched_record[alias] = await self.enrich_references(
                        deepcopy(cache[cache_key]),
                        reference_map=reference_map,
                        cache=cache,
                        visited=visited,
                        depth=depth + 1,
                        max_depth=max_depth,
                    )
                else:
                    enriched_record[alias] = None

        return enriched_record

    async def get_data(
        self,
        table,
        filters: dict = None,
        columns: list = None,
        enrich: bool = True,
    ):
        """
        Fetch records from the database with optional filtering, sorting,
        pagination, and column selection.
        """

        self._assert_safe_identifier(table, "table name")
        filters = filters or {}
        columns = columns or ["*"]
        id = filters.get("id")

        if id is not None:
            await self._verify_record(table, id)
            query = f"SELECT {', '.join(columns)} FROM {table} WHERE id = $1"
            result = await self.db.select(query, (id,))
            record = result[0] if result else None
            if enrich and record:
                record = await self.enrich_references(record)
            return record

        allowed_fields = await self._get_table_columns(table)
        table_columns = allowed_fields
        page = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 50))

        if page_size <= 0:
            page_size = 10
        if page <= 0:
            page = 1

        sort_by = filters.get("sort_by") or "priority"
        order_by = filters.get("order_by") or "ASC"
        if sort_by == "priority" and sort_by not in allowed_fields:
            sort_by = "updated_at"
            order_by = "DESC"

        allowed_sort_columns = {
            "id",
            "name",
            "created_at",
            "updated_at",
        }
        sort_by = sort_by if sort_by in allowed_sort_columns else "updated_at"
        order_by = "DESC" if order_by.upper() == "DESC" else "ASC"

        conditions, params = [], []

        filtered_items = [
            (key, value)
            for key, value in filters.items()
            if key not in {"page", "page_size", "sort_by", "order_by"}
        ]

        for idx, (key, value) in enumerate(filtered_items):
            if key == "start_date" and "tee_date" in table_columns:
                conditions.append(f"t.tee_date >= ${idx + 1}")
                converted_value = self._convert_parameter_type(
                    "tee_date", value
                )
                params.append(converted_value)
            elif key == "end_date" and "tee_date" in table_columns:
                conditions.append(f"t.tee_date <= ${idx + 1}")
                converted_value = self._convert_parameter_type(
                    "tee_date", value
                )
                params.append(converted_value)
            elif key == "start_time" and "tee_time" in table_columns:
                conditions.append(f"t.tee_time >= ${idx + 1}")
                converted_value = self._convert_parameter_type(
                    "tee_time", value
                )
                params.append(converted_value)
            elif key == "end_time" and "tee_time" in table_columns:
                conditions.append(f"t.tee_time <= ${idx + 1}")
                converted_value = self._convert_parameter_type(
                    "tee_time", value
                )
                params.append(converted_value)
            elif key in table_columns:
                conditions.append(f"t.{key} = ${idx + 1}")
                converted_value = self._convert_parameter_type(key, value)
                params.append(converted_value)
            else:
                # Not a real column on this table -- silently ignored
                # rather than interpolated into the WHERE clause unchecked.
                # `key` comes straight from request.query_params for the
                # generic /{collection}/ list endpoint, so building a raw
                # SQL fragment from it without this check is a SQL
                # injection vector.
                logger.warning(
                    f"Ignoring unknown filter '{key}' for collection '{table}'"
                )

        query_conditions = " AND ".join(conditions) if conditions else "1=1"

        count_query = (
            f"SELECT COUNT(*) AS total FROM {table} t WHERE {query_conditions}"
        )
        total_count = await self._get_count(count_query, params)

        offset = (page - 1) * page_size

        secondary_sort = (
            ", t.updated_at ASC"
            if "updated_at" in table_columns
            else ", t.created_at ASC"
        )

        query = f"""
            SELECT {", ".join(columns)}
            FROM {table} t
            WHERE {query_conditions}
            ORDER BY t.{sort_by} {order_by}{secondary_sort}
            LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
        """
        params.extend([page_size, offset])

        try:
            results = await self.db.select(query, tuple(params))
            response = await self._pagination_response(
                results, total_count, page, page_size
            )
            if enrich and response and response.get("data"):
                response["data"] = await self.enrich_references(
                    response["data"]
                )
            return response
        except Error as e:
            raise e
        except Exception as e:
            logger.error(f"Error fetching {table} data: {e}")
            raise Error(
                e, f"An error occurred while fetching {table} data.", 500
            )

    async def _verify_record(
        self, table: str, record_id: int, column: str = "id"
    ):
        """
        Check if a record exists in a table.
        """
        if column == "id" and record_id:
            import uuid

            try:
                uuid.UUID(str(record_id))
            except ValueError:
                logger.warning(f"Invalid UUID format: {record_id}")
                raise Error(msg="Invalid ID format", code=400)

        if not await self.record_exists(table, record_id, column, db=self.db):
            logger.warning(
                f"Record not found in {table} where {column}={record_id}"
            )
            raise Error(msg=f"{table} not found", code=404)

    async def _get_table_columns(self, table_name: str):
        """
        Fetch column names for a given table from the database.
        """
        try:
            query = """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_name = $1
            """
            rows = await self.db.select(query, [table_name])
            if not rows:
                return set()
            return {row["column_name"] for row in rows}
        except Error as e:
            raise e
        except Exception as e:
            logger.error(
                f"Failed to fetch table columns for '{table_name}': {e}"
            )
            raise Error(e, "Failed to fetch table columns", 500) from e

    def _convert_parameter_type(self, key, value):
        """Convert string parameters to appropriate database types."""
        if value is None:
            return value

        if key.endswith("_id") or key in [
            "id",
            "created_by",
            "updated_by",
        ]:
            if isinstance(value, str) and (len(value) >= 36 or "-" in value):
                return value

            try:
                int_val = int(value)
                if int_val > 2147483647:
                    return str(value)
                return int_val
            except (ValueError, TypeError):
                return value
        elif key.startswith("is_"):
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes", "on")
            return bool(value)
        elif (
            key.endswith("_at")
            or key.endswith("_date")
            or key.endswith("_time")
        ):
            if isinstance(value, str):
                try:
                    return parse_datetime(value)
                except (ValueError, TypeError):
                    return value
            return value

        return value

    async def _get_count(self, query, params):
        try:
            total_data = await self.db.select(query, tuple(params))
            return total_data[0]["total"] if total_data else 0
        except Exception as e:
            logger.error(f"Failed to fetch count: {e}")
            raise Error(e, "Failed to fetch count", 500)

    async def _pagination_response(self, data, total_count, page, page_size):
        try:
            total_pages = (total_count // page_size) + (
                1 if total_count % page_size > 0 else 0
            )
            total_pages = max(total_pages, 1) if total_count > 0 else 0

            return {
                "data": data,
                "meta": {
                    "page": page,
                    "page_size": page_size,
                    "total": total_count,
                    "total_pages": total_pages,
                },
            }
        except Exception as e:
            logger.error(f"Failed to generate pagination response: {e}")
            raise Error(e, "Failed to paginate results", 500)

    async def _get_table_column_types(self, table_name: str) -> dict:
        """
        Fetch a mapping of column_name -> data_type for a given table.
        """
        try:
            query = """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = $1 AND table_schema = 'public'
            """
            rows = await self.db.select(query, [table_name])
            return (
                {row["column_name"]: row["data_type"] for row in rows}
                if rows
                else {}
            )
        except Exception as e:
            logger.error(
                f"Failed to fetch column types for '{table_name}': {e}"
            )
            return {}
