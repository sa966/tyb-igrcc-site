from datetime import datetime

from oguild.log import Logger

from .sanitizer import normalize_booleans

logger = Logger("filter").get_logger()


def filter_valid_fields(data: dict, allowed_fields: set):
    """
    Filter incoming data to match allowed fields.
    """
    filtered_data = {
        k: v for k, v in data.items() if k in allowed_fields and v is not None
    }

    if not filtered_data:
        logger.warning(
            "No valid fields found in the incoming data. "
            "Please check the provided fields."
        )
        filtered_data = {"updated_at": datetime.utcnow()}

    return filtered_data


def filter_null_fields(data):
    """
    Recursively remove keys where values are:
    """

    def clean_value(value):
        if isinstance(value, dict) or isinstance(value, list):
            return filter_null_fields(value)
        return value

    def clean_dict(d):
        d = normalize_booleans(d)
        cleaned = {}
        for key, value in d.items():
            if value is None or value == "" or value == "null":
                continue

            nested = clean_value(value)
            cleaned[key] = nested

        return cleaned

    if isinstance(data, list):
        return [
            (
                filter_null_fields(item)
                if isinstance(item, (dict, list))
                else item
            )
            for item in data
        ]
    elif isinstance(data, dict):
        return clean_dict(data)
    else:
        return data
