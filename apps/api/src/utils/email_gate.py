"""Paying needs a verified email (receipts, password reset and Paystack all
depend on it). Every payment entry point uses this one check so the app can
recognise the EMAIL_REQUIRED code and open its "add your email" step."""
from typing import Any, Dict, Optional

from fastapi import HTTPException

EMAIL_REQUIRED = "EMAIL_REQUIRED"


def require_verified_email(account: Optional[Dict[str, Any]]) -> str:
    """Return the account's email, or raise 400 EMAIL_REQUIRED when it is
    missing or not yet verified."""
    account = account or {}
    if isinstance(account.get("data"), list):
        account = account["data"][0] if account["data"] else {}
    email = str(account.get("email") or "").strip()
    if not email:
        raise HTTPException(
            status_code=400,
            detail={
                "code": EMAIL_REQUIRED,
                "message": "Add your email address to continue. We send receipts and booking details there.",
            },
        )
    if account.get("is_verified") is False:
        raise HTTPException(
            status_code=400,
            detail={
                "code": EMAIL_REQUIRED,
                "message": "Verify your email address to continue. We'll send you a 6-digit code.",
            },
        )
    return email
