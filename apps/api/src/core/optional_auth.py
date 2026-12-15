"""The signed-in account on a public route, if any.

Public routes skip the auth middleware (signed-out visitors use them too), so
a bearer token sent along isn't decoded for them; these helpers do that.
"""

from typing import Optional

from fastapi import Request

from src.core.auth import auth


def signed_in_account_id(request: Request) -> Optional[str]:
    header = request.headers.get("Authorization") or ""
    if not header.startswith("Bearer "):
        return None
    try:
        data = auth.validate_token(header[7:], required_type="access")
    except Exception:
        return None
    return str(data["sub"]) if data and data.get("sub") else None
