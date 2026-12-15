import pytest
from fastapi import HTTPException

from src.utils.email_gate import require_verified_email


def test_returns_verified_email():
    assert require_verified_email({"email": "a@b.co", "is_verified": True}) == "a@b.co"


def test_missing_email_raises_code():
    with pytest.raises(HTTPException) as exc:
        require_verified_email({"email": None})
    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "EMAIL_REQUIRED"


def test_unverified_email_raises_code():
    with pytest.raises(HTTPException) as exc:
        require_verified_email({"email": "a@b.co", "is_verified": False})
    assert exc.value.detail["code"] == "EMAIL_REQUIRED"


def test_unwraps_get_data_shape():
    assert require_verified_email({"data": [{"email": "a@b.co", "is_verified": True}]}) == "a@b.co"
