import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Union
from uuid import UUID

import pyseto
import pyseto.exceptions
from decouple import config
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from oguild.response import Error
from passlib.context import CryptContext
from pyseto import Key

from src import logger


# `dev` accounts are club staff for every permission purpose (client
# decision): anywhere a role list admits "staff", it admits "dev" too.
STAFF_ROLES = frozenset({"staff", "dev"})
ADMIN_OR_STAFF_ROLES = frozenset({"admin"}) | STAFF_ROLES


def expand_staff_roles(roles) -> List[str]:
    """`roles` plus every STAFF_ROLES member when it lists "staff"."""
    roles = list(roles or [])
    if "staff" in roles:
        roles.extend(r for r in sorted(STAFF_ROLES) if r not in roles)
    return roles


class Auth:
    """
    Authentication class using PASETO tokens for secure authentication.
    """

    PAGE_ACCESS_MAP = {
        "admin": ["admin", "staff", "dev"],
        "staff": ["admin", "staff", "dev", "starter"],
        "golfer": ["admin", "staff", "dev", "golfer"],
        "user": ["admin", "staff", "dev", "starter", "golfer", "marshal"],
    }

    def __init__(self):
        self.access_token_expire_minutes = config(
            "ACCESS_TOKEN_EXPIRE_MINUTES", default=15, cast=int
        )
        self.refresh_token_expire_days = config(
            "REFRESH_TOKEN_EXPIRE_DAYS", default=30, cast=int
        )

        self.password_context = CryptContext(
            schemes=["argon2"], deprecated="auto"
        )

        secret_key_str = config("SECRET_KEY", default=None)
        if not secret_key_str:
            raise Error(
                "SECRET_KEY environment variable is required but not set", 400
            )

        key_material = hashlib.sha256(secret_key_str.encode()).digest()
        self.secret_key = Key.new(version=4, purpose="local", key=key_material)
        self.security = HTTPBearer()

    def hash_password(self, password: str) -> str:
        """
        Hash a password using Argon2.
        """
        return self.password_context.hash(password)

    def verify_password(
        self, plain_password: str, hashed_password: str
    ) -> bool:
        """
        Verify a password against its hash.
        """
        return self.password_context.verify(plain_password, hashed_password)

    def generate_token(
        self,
        user_data: Dict[str, Any],
        token_type: str = "access",
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """
        Generate a PASETO token.
        """
        now = datetime.now(timezone.utc)

        if expires_delta:
            exp_seconds = int(expires_delta.total_seconds())
        elif token_type == "refresh":
            exp_seconds = int(
                timedelta(days=self.refresh_token_expire_days).total_seconds()
            )
        else:
            exp_seconds = int(
                timedelta(
                    minutes=self.access_token_expire_minutes
                ).total_seconds()
            )

        exp_time = now + timedelta(seconds=exp_seconds)

        payload = {
            **user_data,
            "token_type": token_type,
            "iat": now.isoformat(),
            "exp": exp_time.isoformat(),
            "jti": secrets.token_hex(16),
        }

        token_bytes = pyseto.encode(
            self.secret_key,
            payload,
            serializer=json,
        )
        return token_bytes.decode("utf-8")

    def create_access_token(self, data: Dict[str, Any]) -> str:
        """
        Create an access token with the provided data.
        """
        return self.generate_token(data, token_type="access")

    def create_refresh_token(self, data: Dict[str, Any]) -> str:
        """
        Create a refresh token with the provided data.
        """
        return self.generate_token(data, token_type="refresh")

    def decode_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Decode and validate a PASETO token.
        """
        try:
            if isinstance(token, str):
                token_bytes = token.encode("utf-8")
            else:
                token_bytes = token

            decoded_token = pyseto.decode(
                keys=[self.secret_key],
                token=token_bytes,
                deserializer=json,
            )

            payload = decoded_token.payload
            if isinstance(payload, dict):
                return payload
            else:
                logger.error(f"Unexpected payload type: {type(payload)}")
                raise Error(
                    "Invalid token format", status.HTTP_401_UNAUTHORIZED
                )

        except pyseto.exceptions.VerifyError as e:
            if "Token expired" not in str(e):
                logger.warning(f"Token verification failed: {e}")
            return None
        except Exception as e:
            logger.warning(f"Token decoding failed: {e}")
            return None

    def generate_token_pair(
        self,
        user_data: Dict[str, Any],
        *,
        access_expires: Optional[timedelta] = None,
        refresh_expires: Optional[timedelta] = None,
    ) -> Dict[str, str]:
        """
        Generate both access and refresh tokens.
        """
        access_token = self.generate_token(
            user_data=user_data,
            token_type="access",
            expires_delta=access_expires,
        )

        refresh_token = self.generate_token(
            user_data=user_data,
            token_type="refresh",
            expires_delta=refresh_expires,
        )

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    def hash_token(self, token: str) -> str:
        """
        Hash a token for storage.
        """
        return hashlib.sha256(token.encode()).hexdigest()

    def refresh_access_token(self, refresh_token: str) -> Optional[str]:
        """
        Generate a new access token using a valid refresh token.
        """
        token_data = self.decode_token(refresh_token)

        if not token_data or token_data.get("token_type") != "refresh":
            return None

        return self.generate_token(user_data=token_data, token_type="access")

    def validate_token(
        self, token: str, required_type: str = "access"
    ) -> Optional[Dict[str, Any]]:
        """
        Validate a token and return user data if valid.
        """
        try:
            token_data = self.decode_token(token)
        except (Error, Exception):
            return None

        if not token_data:
            return None

        if required_type and token_data.get("token_type") != required_type:
            return None

        if "is_active" in token_data and not token_data.get("is_active"):
            return None

        return token_data

    def require_permission(
        self, user: Dict[str, Any], roles: List[str]
    ) -> None:
        """
        Raise an error if the user does not have one of the required roles.
        """

        account_type = user.get("account_type")
        if account_type not in expand_staff_roles(roles):
            roles_str = " or ".join(roles)
            raise Error(f"Only {roles_str} can perform this action", 403)

    def check_permission(
        self, user: Dict[str, Any], roles: List[str]
    ) -> bool:
        """
        Check if user has one of the required roles. Returns True/False.
        """
        account_type = user.get("account_type")
        return account_type in expand_staff_roles(roles)

    def is_admin_or_staff(self, user: Optional[Dict[str, Any]]) -> bool:
        """
        Case-insensitive check for the admin/staff role group. Was
        previously duplicated identically in
        src/modules/tee_time/router.py and src/modules/membership/router.py.
        See tyb-platform/AUDIT.md B2.
        """
        if not isinstance(user, dict):
            return False
        account_type = str(user.get("account_type") or "").lower()
        return account_type in ADMIN_OR_STAFF_ROLES

    def is_admin_staff_or_starter(self, user: Dict[str, Any]) -> bool:
        """
        Case-insensitive check for the admin/staff/starter role group used
        by tee-time and round "starter" endpoints. Was previously
        duplicated (with slightly different casing behavior each time) in
        src/modules/tee_time/router.py and src/modules/round/router.py --
        centralized here so it has one definition. See
        tyb-platform/AUDIT.md B2.
        """
        account_type = str(user.get("account_type") or "").lower()
        return account_type in ADMIN_OR_STAFF_ROLES | {"starter"}

    def validate_page_access(self, page: str, account_type: str) -> None:
        """
        Validate if a user's account_type has access to the specified page.
        """
        if not page:
            return

        page = page.lower()
        allowed_types = self.PAGE_ACCESS_MAP.get(page)

        if not allowed_types:
            raise Error(
                f"Invalid page type: {page}. Must be one of: admin, staff, golfer, user",
                400,
            )

        if account_type not in allowed_types:
            raise Error(f"Access denied.", 403)


auth = Auth()
