import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from typing import Any as AnyType
from typing import Dict, Type
from uuid import UUID

from fastapi import Request
from google.protobuf.json_format import MessageToDict, Parse
from google.protobuf.message import Message

from src.utils.sanitizer import get_local_datetime

from .filter import filter_null_fields


def camel_to_snake(name: str) -> str:
    """
    Convert camelCase string to snake_case.
    """
    s1 = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub("([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def snake_to_camel(name: str) -> str:
    """
    Convert snake_case string to camelCase.
    """
    components = name.split("_")
    return components[0] + "".join(x.capitalize() for x in components[1:])


def convert_dict_keys_to_snake_case(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Recursively convert all dictionary keys from camelCase to snake_case.
    """
    if not isinstance(data, dict):
        return data

    result = {}
    for key, value in data.items():
        snake_key = camel_to_snake(key)
        if isinstance(value, dict):
            result[snake_key] = convert_dict_keys_to_snake_case(value)
        elif isinstance(value, list):
            result[snake_key] = [
                (
                    convert_dict_keys_to_snake_case(item)
                    if isinstance(item, dict)
                    else item
                )
                for item in value
            ]
        else:
            result[snake_key] = value

    return result


def convert_value(value: Any) -> Any:
    """
    Convert value to a JSON-serializable format, recursing into dicts/lists.
    Converts UTC datetime objects to local timezone before serialization.
    """
    if value is None:
        return value
    elif isinstance(value, dict):
        return {key: convert_value(item) for key, item in value.items()}
    elif isinstance(value, list):
        return [convert_value(item) for item in value]
    elif isinstance(value, (UUID, str)):
        return str(value)
    elif isinstance(value, datetime):
        # Convert UTC datetime to local timezone for display
        if value.tzinfo == timezone.utc or value.tzinfo is None:
            # If it's UTC or naive, convert to local time
            if value.tzinfo is None:
                # For naive datetime, assume it's UTC
                value = value.replace(tzinfo=timezone.utc)
            # Get local timezone and convert
            local_tz = get_local_datetime().tzinfo
            local_dt = value.astimezone(local_tz)
            return local_dt.isoformat()
        return value.isoformat()
    elif isinstance(value, date):
        return value.isoformat()
    elif isinstance(value, Decimal):
        return float(value)
    elif isinstance(value, (int, float, bool)):
        return value
    elif isinstance(value, bytes):
        return value.decode("utf-8")
    else:
        try:
            return str(value)
        except:
            return value


def convert_dict_keys_to_camel_case(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Recursively convert all dictionary keys from snake_case to camelCase.
    """
    if not isinstance(data, dict):
        return data

    result = {}
    for key, value in data.items():
        camel_key = snake_to_camel(str(key))
        if isinstance(value, dict):
            result[camel_key] = convert_dict_keys_to_camel_case(value)
        elif isinstance(value, list):
            result[camel_key] = [
                (
                    convert_dict_keys_to_camel_case(item)
                    if isinstance(item, dict)
                    else convert_value(item)
                )
                for item in value
            ]
        else:
            result[camel_key] = convert_value(value)

    return result


def serialize_response(
    data: Any, use_camel_case: bool = False
) -> Dict[str, Any]:
    """
    Serialize response data, optionally converting field names to camelCase.

    Defaults to snake_case: the wire contract is snake_case everywhere
    (matching the database and the shared mobile schema). camelCase is only
    kept for legacy callers that explicitly request it.
    """

    data = filter_null_fields(data)
    if isinstance(data, dict):
        return (
            convert_dict_keys_to_camel_case(data) if use_camel_case else convert_value(data)
        )
    elif isinstance(data, list):
        return [
            (
                convert_dict_keys_to_camel_case(item)
                if isinstance(item, dict) and use_camel_case
                else convert_value(item)
            )
            for item in data
        ]
    else:
        return convert_value(data)


def serialize_request(data: Any, use_snake_case: bool = True) -> Any:
    """
    Serialize request data, optionally converting field names to snake_case.
    Handles None/null values by returning an empty dict.
    """
    if data is None:
        return {}
    elif isinstance(data, dict):
        return (
            convert_dict_keys_to_snake_case(data) if use_snake_case else data
        )
    elif isinstance(data, list):
        return [
            (
                convert_dict_keys_to_snake_case(item)
                if isinstance(item, dict) and use_snake_case
                else (item if isinstance(item, dict) else item)
            )
            for item in data
        ]
    else:
        return data


async def parse_request(
    request: Request, protobuf_class: Type[Message]
) -> Message:
    """
    Parse request to protobuf message.
    """
    body = await request.json()
    return Parse(json.dumps(body), protobuf_class())
