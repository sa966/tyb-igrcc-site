import os
import json
import time
from urllib.request import urlopen

import firebase_admin
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials
from google.auth.transport import requests
from google.oauth2 import id_token
from jose import jwt
from oguild.response import Error as CustomError

from src import logger


class FirebaseAuth:
    def __init__(self, service_account_path: str):
        self.service_account_path = service_account_path
        self._initialized = False
        self._initialize()

    def _initialize(self):
        if not self._initialized:
            resolved_path = self._resolve_service_account_path()
            cred = credentials.Certificate(resolved_path)
            firebase_admin.initialize_app(cred)
            self._initialized = True

    def _resolve_service_account_path(self) -> str:
        """
        Determine the correct path to the Firebase service account JSON.
        Order of precedence:
        """
        env_path = os.getenv("FIREBASE_CREDENTIALS_PATH")
        if env_path and os.path.isfile(env_path):
            return env_path

        if self.service_account_path and os.path.isfile(
            self.service_account_path
        ):
            return self.service_account_path

        alt_path = (
            f"{self.service_account_path}.json"
            if self.service_account_path
            else None
        )
        if alt_path and os.path.isfile(alt_path):
            logger.warning(
                f"Using alternative Firebase credentials path: {alt_path}"
            )
            return alt_path

        attempted = [
            p for p in [env_path, self.service_account_path, alt_path] if p
        ]
        raise CustomError(
            msg=(
                "Firebase credentials file not found. Set FIREBASE_CREDENTIALS_PATH or "
                f"ensure one of these paths exists: {attempted}"
            ),
            code=500,
        )

    def decode_token(self, id_token: str) -> dict:
        """
        Verifies and decodes a Firebase ID token.
        Raises HTTPException on failure.
        """
        if not id_token:
            logger.error("Missing Firebase ID token")
            raise CustomError(msg="Missing Firebase ID token", code=400)

        try:
            return firebase_auth.verify_id_token(id_token)
        except Exception as e:
            logger.error(f"Error decoding Firebase ID token: {e}")
            raise CustomError(
                e=e, msg="Failed to decode Firebase ID token", code=500
            )

    def extract_user_info(self, decoded: dict) -> dict:
        """
        Extracts useful user fields from decoded token.
        """

        return {
            "uid": decoded.get("uid"),
            "username": decoded.get("email"),
            "full_name": decoded.get("name"),
            "profile_image": decoded.get("picture"),
            "email_verified": decoded.get("email_verified", False),
            "provider": "google",
        }


class GoogleAuth:
    """
    Google OAuth authentication implementation.
    """

    def __init__(self, client_id: str = None, client_ids: list = None):
        """
        Initialize GoogleAuth.
        """
        self.client_ids = []

        if client_id:
            self.client_ids.append(client_id)

        if client_ids:
            self.client_ids.extend(client_ids)

        env_client_ids = os.getenv("GOOGLE_CLIENT_IDS")
        if env_client_ids:
            ids_from_env = [cid.strip() for cid in env_client_ids.split(",")]
            self.client_ids.extend(ids_from_env)

        if not self.client_ids:
            single_id = os.getenv("GOOGLE_CLIENT_ID")
            if single_id:
                self.client_ids.append(single_id)

        if not self.client_ids:
            logger.warning(
                "No Google Client IDs configured. Google token verification may fail. "
                "Set GOOGLE_CLIENT_IDS (comma-separated) or GOOGLE_CLIENT_ID environment variable."
            )

        self.request = requests.Request()

    def decode_token(self, id_token_str: str) -> dict:
        """
        Verifies and decodes a Google ID token.
        """
        if not id_token_str:
            logger.error("Missing Google ID token")
            raise CustomError(msg="Missing Google ID token", code=400)

        # A Google ID token is a JWS (header.payload.signature). Reject
        # anything else as a bad credential (401) before the configuration
        # check, mirroring AppleAuth.decode_token.
        if id_token_str.count(".") != 2:
            raise CustomError(msg="Invalid Google ID token", code=401)

        if not self.client_ids:
            raise CustomError(msg="No Google Client IDs configured", code=500)

        last_error = None
        for client_id in self.client_ids:
            try:
                token_info = id_token.verify_oauth2_token(
                    id_token_str, self.request, client_id
                )
                return token_info
            except ValueError as e:
                last_error = e
                continue
            except Exception as e:
                last_error = e
                continue

        logger.error(
            f"Error decoding Google ID token with all client IDs: {last_error}"
        )
        # A token that fails verification against every configured client id
        # is a bad credential, not a server fault.
        # Not passing e=: oguild maps a ValueError cause to 400 and would
        # echo the verifier's message back to the client. It's logged above.
        raise CustomError(msg="Failed to decode Google ID token", code=401)

    def extract_user_info(self, decoded: dict) -> dict:
        """
        Extracts useful user fields from decoded token.
        """

        return {
            "uid": decoded.get("sub"),
            "username": decoded.get("email"),
            "full_name": decoded.get("name"),
            "profile_image": decoded.get("picture"),
            "email_verified": decoded.get("email_verified", False),
            "provider": "google",
        }


class AppleAuth:
    APPLE_ISSUER = "https://appleid.apple.com"
    APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"

    def __init__(self, client_id: str = None, client_ids: list = None):
        self.client_ids = []

        if client_id:
            self.client_ids.append(client_id)

        if client_ids:
            self.client_ids.extend(client_ids)

        env_client_ids = os.getenv("APPLE_CLIENT_IDS")
        if env_client_ids:
            ids_from_env = [cid.strip() for cid in env_client_ids.split(",")]
            self.client_ids.extend([cid for cid in ids_from_env if cid])

        if not self.client_ids:
            single_id = os.getenv("APPLE_CLIENT_ID")
            if single_id:
                self.client_ids.append(single_id)

        self._jwks_cache = None
        self._jwks_cache_expires_at = 0
        self._jwks_cache_ttl_seconds = 3600

    def _get_jwks(self) -> dict:
        now = int(time.time())
        if self._jwks_cache and now < self._jwks_cache_expires_at:
            return self._jwks_cache

        try:
            with urlopen(self.APPLE_JWKS_URL, timeout=10) as response:  # nosec
                data = json.loads(response.read().decode("utf-8"))
        except Exception as e:
            logger.error(f"Failed to fetch Apple JWKS: {e}")
            raise CustomError(msg="Unable to validate Apple token", code=500)

        self._jwks_cache = data
        self._jwks_cache_expires_at = now + self._jwks_cache_ttl_seconds
        return data

    def _get_signing_key(self, kid: str) -> dict:
        keys = self._get_jwks().get("keys", [])
        for key in keys:
            if key.get("kid") == kid:
                return key
        raise CustomError(msg="Unable to find Apple signing key", code=401)

    def decode_token(self, id_token_str: str) -> dict:
        if not id_token_str:
            raise CustomError(msg="Missing Apple ID token", code=400)

        try:
            header = jwt.get_unverified_header(id_token_str)
        except Exception as e:
            logger.error(f"Failed to parse Apple token header: {e}")
            raise CustomError(msg="Invalid Apple ID token", code=401)

        kid = header.get("kid")
        if not kid:
            raise CustomError(msg="Invalid Apple token header", code=401)

        if not self.client_ids:
            # Without a configured audience any Apple token minted for any
            # app would verify; fail closed instead.
            logger.error("Apple login rejected: APPLE_CLIENT_IDS not configured")
            raise CustomError(msg="Apple sign-in is not configured", code=500)

        signing_key = self._get_signing_key(kid)

        last_error = None
        for audience in self.client_ids:
            try:
                return jwt.decode(
                    id_token_str,
                    signing_key,
                    algorithms=["RS256"],
                    audience=audience,
                    issuer=self.APPLE_ISSUER,
                )
            except Exception as e:
                last_error = e
                continue

        logger.error(f"Error decoding Apple ID token: {last_error}")
        raise CustomError(msg="Failed to decode Apple ID token", code=401)

    def extract_user_info(self, decoded: dict) -> dict:
        full_name = " ".join(
            [v for v in [decoded.get("given_name"), decoded.get("family_name")] if v]
        ).strip()
        return {
            "uid": decoded.get("sub"),
            "username": decoded.get("email"),
            "full_name": full_name or None,
            "profile_image": None,
            "email_verified": bool(decoded.get("email_verified", False)),
            "provider": "apple",
        }


firebase_auth_manager = FirebaseAuth(
    service_account_path=os.getenv(
        "FIREBASE_CREDENTIALS_PATH",
        "/app/storage/private/golfApp-auth-firebase.json",
    )
)

google_auth_manager = GoogleAuth()
apple_auth_manager = AppleAuth()
