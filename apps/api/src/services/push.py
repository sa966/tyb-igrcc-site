import json
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import aiohttp
import firebase_admin
import httpx
from firebase_admin import credentials, messaging
from jose import jwt as jose_jwt
from oguild.log import Logger

from src import database

logger = Logger("push_service").get_logger()


class PushService:
    def __init__(self):
        self.db = database
        self._firebase_initialized = False
        self._apns_jwt_token: Optional[str] = None
        self._apns_jwt_expires_at: int = 0

    async def send_user_push(
        self,
        user_id: str,
        title: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
        notification_id: Optional[str] = None,
        token_type: str = "push",
    ) -> Dict[str, Any]:
        payload_data = dict(data or {})
        if action_url and "action_url" not in payload_data:
            payload_data["action_url"] = action_url
        # Always stamp the recipient so the app can ignore a tap on a push
        # meant for a different account (shared device / account switch).
        # Set last so caller-supplied data can't spoof it.
        payload_data["account_id"] = str(user_id)
        device_tokens = await self._get_active_device_tokens(user_id, token_type)
        if not device_tokens:
            return {"sent": 0, "failed": 0, "skipped": 0, "results": []}

        results = []
        for token in device_tokens:
            result = await self._send_to_device(
                token=token,
                title=title,
                message=message,
                data=payload_data,
            )
            results.append(result)
            await self._record_delivery(
                account_id=user_id,
                notification_id=notification_id,
                token=token,
                result=result,
                payload={
                    "title": title,
                    "message": message,
                    "data": payload_data,
                    "token_type": token_type,
                },
            )

        return {
            "sent": len([r for r in results if r["status"] == "sent"]),
            "failed": len([r for r in results if r["status"] == "failed"]),
            "skipped": len([r for r in results if r["status"] == "skipped"]),
            "results": results,
        }

    async def _get_active_device_tokens(
        self, user_id: str, token_type: str
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT dt.*
            FROM device_tokens dt
            LEFT JOIN sessions s ON s.id = dt.session_id
            WHERE dt.account_id = $1
              AND dt.token_type = $2
              AND dt.is_active = true
              AND (
                dt.session_id IS NULL
                OR (
                    s.status = 'active'
                    AND s.expires_at > CURRENT_TIMESTAMP
                )
              )
            ORDER BY dt.updated_at DESC
        """
        rows = await self.db.select(query, (user_id, token_type))
        return [dict(row) for row in rows] if rows else []

    def _provider_order(self, token: Dict[str, Any]) -> List[str]:
        platform = (token.get("platform") or "").lower()
        configured_provider = (token.get("provider") or "").lower()

        if configured_provider:
            if platform == "android" and configured_provider not in {"fcm", "expo"}:
                return ["fcm", "expo"]
            return [configured_provider]

        if platform == "android":
            return ["fcm", "expo"]
        if platform == "ios":
            if token.get("token_type") in {"voip", "pushkit", "callkit"}:
                return ["apns_voip", "expo"]
            return ["apns", "expo"]
        return ["expo"]

    async def _send_to_device(
        self,
        token: Dict[str, Any],
        title: str,
        message: str,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        providers = self._provider_order(token)
        last_error = None

        for provider in providers:
            try:
                if provider == "fcm":
                    response_id = self._send_via_fcm(token, title, message, data)
                    await self._touch_token(token["id"])
                    return {
                        "status": "sent",
                        "provider": "fcm",
                        "provider_message_id": response_id,
                    }

                if provider == "expo":
                    response_id = await self._send_via_expo(token, title, message, data)
                    await self._touch_token(token["id"])
                    return {
                        "status": "sent",
                        "provider": "expo",
                        "provider_message_id": response_id,
                    }

                if provider in {"apns", "apns_voip"}:
                    response_id = await self._send_via_apns(
                        token=token,
                        title=title,
                        message=message,
                        data=data,
                        push_type=provider,
                    )
                    await self._touch_token(token["id"])
                    return {
                        "status": "sent",
                        "provider": provider,
                        "provider_message_id": response_id,
                    }

            except Exception as e:
                last_error = str(e)
                logger.warning(
                    f"Push send failed for provider={provider} token_id={token.get('id')}: {e}"
                )
                continue

        return {
            "status": "failed",
            "provider": providers[-1] if providers else None,
            "error": last_error or "No provider available",
        }

    def _ensure_firebase_initialized(self) -> None:
        if self._firebase_initialized:
            return

        if not firebase_admin._apps:
            path = os.getenv("FIREBASE_CREDENTIALS_PATH")
            if not path or not os.path.isfile(path):
                raise ValueError("FCM credentials are not configured")
            cred = credentials.Certificate(path)
            firebase_admin.initialize_app(cred)

        self._firebase_initialized = True

    def _send_via_fcm(
        self,
        token: Dict[str, Any],
        title: str,
        message: str,
        data: Dict[str, Any],
    ) -> str:
        self._ensure_firebase_initialized()
        push_token = token.get("push_token")
        if not push_token:
            raise ValueError("Missing push token")

        normalized_data = {
            str(k): (
                json.dumps(v) if isinstance(v, (dict, list)) else str(v)
            )
            for k, v in (data or {}).items()
        }

        payload = messaging.Message(
            token=push_token,
            notification=messaging.Notification(title=title, body=message),
            data=normalized_data,
            android=messaging.AndroidConfig(priority="high"),
        )
        return messaging.send(payload)

    async def _send_via_expo(
        self,
        token: Dict[str, Any],
        title: str,
        message: str,
        data: Dict[str, Any],
    ) -> str:
        push_token = token.get("push_token") or ""
        if not push_token.startswith("ExponentPushToken["):
            raise ValueError("Token is not a valid Expo push token")

        payload = {
            "to": push_token,
            "title": title,
            "body": message,
            "data": data or {},
            "priority": "high",
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        expo_access_token = os.getenv("EXPO_ACCESS_TOKEN")
        if expo_access_token:
            headers["Authorization"] = f"Bearer {expo_access_token}"

        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://exp.host/--/api/v2/push/send",
                json=payload,
                headers=headers,
            ) as response:
                body = await response.json()
                if response.status >= 300:
                    raise ValueError(f"Expo error: {body}")

                data_node = body.get("data") or {}
                status = data_node.get("status")
                if status != "ok":
                    details = data_node.get("details", {})
                    error_code = details.get("error")
                    if error_code == "DeviceNotRegistered":
                        await self._deactivate_token(token["id"])
                    raise ValueError(f"Expo delivery failed: {body}")

                return data_node.get("id")

    def _read_apns_private_key(self) -> str:
        direct_value = os.getenv("APNS_PRIVATE_KEY")
        if direct_value:
            return direct_value

        path = os.getenv("APNS_PRIVATE_KEY_PATH")
        if path and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()

        raise ValueError(
            "APNS private key not configured. Set APNS_PRIVATE_KEY or APNS_PRIVATE_KEY_PATH."
        )

    def _get_apns_jwt_token(self) -> str:
        key_id = os.getenv("APNS_KEY_ID")
        team_id = os.getenv("APNS_TEAM_ID")
        if not key_id or not team_id:
            raise ValueError("APNS_KEY_ID and APNS_TEAM_ID are required for APNS")

        now = int(time.time())
        if self._apns_jwt_token and now < self._apns_jwt_expires_at:
            return self._apns_jwt_token

        private_key = self._read_apns_private_key()
        payload = {
            "iss": team_id,
            "iat": now,
        }
        headers = {
            "kid": key_id,
            "alg": "ES256",
        }

        token = jose_jwt.encode(
            payload,
            private_key,
            algorithm="ES256",
            headers=headers,
        )
        self._apns_jwt_token = token
        self._apns_jwt_expires_at = now + (50 * 60)  # 50 minutes
        return token

    def _apns_endpoint(self) -> str:
        use_sandbox = os.getenv("APNS_USE_SANDBOX", "false").lower() == "true"
        host = "api.sandbox.push.apple.com" if use_sandbox else "api.push.apple.com"
        return f"https://{host}"

    async def _send_via_apns(
        self,
        token: Dict[str, Any],
        title: str,
        message: str,
        data: Dict[str, Any],
        push_type: str,
    ) -> str:
        device_token = token.get("push_token") or ""
        if not device_token:
            raise ValueError("Missing APNS device token")

        bundle_id = os.getenv("APNS_BUNDLE_ID")
        if not bundle_id:
            raise ValueError("APNS_BUNDLE_ID is required for APNS")

        token_type = (token.get("token_type") or "push").lower()
        is_voip = push_type == "apns_voip" or token_type in {"voip", "pushkit", "callkit"}
        apns_voip_topic = os.getenv("APNS_VOIP_TOPIC")
        apns_topic = (
            apns_voip_topic
            if is_voip and apns_voip_topic
            else (f"{bundle_id}.voip" if is_voip else bundle_id)
        )
        apns_push_type = "voip" if is_voip else "alert"

        normalized_custom_data = {
            str(k): v for k, v in (data or {}).items()
        }
        aps_payload = {
            "aps": {
                "sound": "default",
            }
        }
        if is_voip:
            aps_payload["aps"]["content-available"] = 1
        else:
            aps_payload["aps"]["alert"] = {
                "title": title,
                "body": message,
            }

        payload = {
            **normalized_custom_data,
            **aps_payload,
        }

        jwt_token = self._get_apns_jwt_token()
        headers = {
            "authorization": f"bearer {jwt_token}",
            "apns-topic": apns_topic,
            "apns-push-type": apns_push_type,
            "apns-priority": "10",
            "content-type": "application/json",
        }

        endpoint = f"{self._apns_endpoint()}/3/device/{device_token}"
        async with httpx.AsyncClient(http2=True, timeout=15.0) as client:
            response = await client.post(
                endpoint,
                headers=headers,
                json=payload,
            )

            apns_id = response.headers.get("apns-id")
            if response.status_code == 410:
                await self._deactivate_token(token["id"])
                raise ValueError("APNS token expired or unregistered")
            if response.status_code >= 400:
                detail = None
                try:
                    detail = response.json()
                except Exception:
                    detail = response.text
                raise ValueError(f"APNS error ({response.status_code}): {detail}")

        return apns_id or f"apns:{int(time.time())}"

    async def _touch_token(self, token_id: str) -> None:
        await self.db.commit(
            """
            UPDATE device_tokens
            SET last_used_at = CURRENT_TIMESTAMP,
                last_validated_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            """,
            (token_id,),
        )

    async def _deactivate_token(self, token_id: str) -> None:
        await self.db.commit(
            """
            UPDATE device_tokens
            SET is_active = false,
                invalidated_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            """,
            (token_id,),
        )

    async def _record_delivery(
        self,
        account_id: str,
        notification_id: Optional[str],
        token: Dict[str, Any],
        result: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> None:
        sent_at = datetime.now(timezone.utc) if result.get("status") == "sent" else None
        await self.db.commit(
            """
            INSERT INTO notification_deliveries (
                notification_id,
                account_id,
                device_token_id,
                channel,
                provider,
                status,
                provider_message_id,
                error_message,
                payload,
                sent_at
            )
            VALUES ($1, $2, $3, 'push', $4, $5, $6, $7, $8, $9)
            """,
            (
                notification_id,
                account_id,
                token.get("id"),
                result.get("provider"),
                result.get("status"),
                result.get("provider_message_id"),
                result.get("error"),
                payload,
                sent_at,
            ),
        )


push_service = PushService()
