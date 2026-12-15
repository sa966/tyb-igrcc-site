import contextvars
import hashlib
import hmac
import json
import urllib.parse
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

import httpx
from decouple import config
from oguild.logs import Logger
from oguild.response import Error

from src import Database, database
from src.core.database import current_connection
from src.core.manager import BaseManager
from src.modules.account.manager import AccountManager
from src.services.http import HttpService
from src.services.settings_service import DEFAULT_SETTINGS, settings_service
from src.services.apple_iap import AppleIAPService
from src.services.apple_notifications import (
    AppleNotificationVerifier,
    iso_ms_to_datetime,
)
from src.utils.qr_code import generate_payment_qr_code

from .realtime import dashboard_realtime_service

logger = Logger("payment").get_logger()


# Payment success is stored as one canonical value. Older rows (and the raw
# Paystack verify response) use "success"; manual/webhook rows used
# "completed". Every read goes through is_payment_successful() so both keep
# working, and every write stores PAYMENT_STATUS_SUCCESS.
PAYMENT_STATUS_SUCCESS = "completed"
WALLET_TOPUP_MIN = Decimal("1000")
WALLET_TOPUP_MAX = Decimal("10000000")
PAYMENT_SUCCESS_STATUSES = frozenset({"completed", "success", "successful", "paid"})
# Wire value the payer-facing status/verify endpoints have always returned
# (the mobile app polls for status == "success").
PAYMENT_STATUS_SUCCESS_WIRE = "success"
# Money already settled but owed back to the payer (seat could not be held).
PAYMENT_STATUS_REFUND_PENDING = "refund_pending"
# States a later gateway "success" must never overwrite.
PAYMENT_HELD_STATUSES = frozenset({"refund_pending", "refunded", "partially_refunded", "reversed"})
PAYMENT_FAILURE_STATUSES = frozenset({"failed", "cancelled", "abandoned", "reversed"})
CONFIRMED_BOOKING_STATUSES = frozenset({"confirmed", "success"})


def normalize_payment_status(status: Any) -> str:
    value = str(status or "").strip().lower()
    if value in PAYMENT_SUCCESS_STATUSES:
        return PAYMENT_STATUS_SUCCESS
    return value


def is_payment_successful(status: Any) -> bool:
    return str(status or "").strip().lower() in PAYMENT_SUCCESS_STATUSES


def _is_unique_violation(exc: BaseException) -> bool:
    current: Optional[BaseException] = exc
    while current is not None:
        if getattr(current, "sqlstate", None) == "23505":
            return True
        text = str(current).lower()
        if "duplicate key value violates unique constraint" in text:
            return True
        current = current.__cause__
    return False


# Side effects (golfer/staff notifications, dashboard pushes) raised while a
# payment pipeline runs inside one transaction (webhook, verify) are queued
# here and sent only after that transaction commits, so a rolled-back
# transaction never tells anyone "confirmed" or "refunded".
_post_commit_queue: contextvars.ContextVar[Optional[list]] = contextvars.ContextVar(
    "payment_post_commit_queue", default=None
)


async def run_after_commit(fn, *args, **kwargs) -> Any:
    """Call `fn(*args, **kwargs)` now, or -- inside a
    `send_after_commit()` scope -- queue it until that scope's transaction
    has committed (it is dropped if the transaction fails)."""
    queue = _post_commit_queue.get()
    if queue is None:
        return await fn(*args, **kwargs)
    queue.append((fn, args, kwargs))
    return None


@asynccontextmanager
async def send_after_commit():
    """Wrap a `database.transaction()` block: work queued via
    run_after_commit() inside it runs after the block exits cleanly (i.e.
    committed) and is discarded if it raises. Nested scopes join the
    outermost one."""
    if _post_commit_queue.get() is not None:
        yield
        return
    queue: list = []
    token = _post_commit_queue.set(queue)
    try:
        yield
    finally:
        _post_commit_queue.reset(token)
    # Only reached when the body (and so the transaction) succeeded.
    for fn, args, kwargs in queue:
        try:
            await fn(*args, **kwargs)
        except Exception as exc:
            logger.error(f"Post-commit side effect {getattr(fn, '__name__', fn)} failed: {exc}")


def _recurring_charge_keys(data: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Subscription code / plan code / customer email of a Paystack
    subscription (recurring) charge; {} for an ordinary one-off charge."""
    data = data or {}
    subscription = data.get("subscription")
    sub_code = data.get("subscription_code") or (
        subscription.get("subscription_code") if isinstance(subscription, dict) else None
    )
    plan = data.get("plan")
    plan_code = plan.get("plan_code") if isinstance(plan, dict) else None
    if not sub_code and not plan_code:
        return {}
    customer = data.get("customer")
    email = customer.get("email") if isinstance(customer, dict) else None
    return {"subscription_code": sub_code, "plan_code": plan_code, "email": email}


def _parse_gateway_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


async def _disable_paystack_subscription_quietly(subscription_code: str) -> bool:
    """Disable a Paystack subscription; never raises (logged instead)."""
    try:
        await PaystackService().disable_subscription(subscription_code)
        return True
    except Exception as exc:
        logger.error(f"Could not disable Paystack subscription {subscription_code}: {exc}")
        return False


class _RollbackSavepoint(Exception):
    """Raised inside `Payment._atomic()` to roll its savepoint back after an
    expected, already-handled failure (e.g. a swallowed unique violation)."""


def payment_status_for_wire(status: Any) -> str:
    """Status as the payer-facing endpoints expose it (legacy "success")."""
    if is_payment_successful(status):
        return PAYMENT_STATUS_SUCCESS_WIRE
    return str(status or "").strip().lower()


class PaystackService:
    """Paystack payment gateway integration service"""

    def __init__(self):
        self.secret_key = config("PAYSTACK_SECRET_KEY", default=None)
        self.public_key = config("PAYSTACK_PUBLIC_KEY", default=None)
        self.base_url = config(
            "PAYSTACK_BASE_URL", default="https://api.paystack.co"
        )
        self.callback_url = config("PAYSTACK_CALLBACK_URL", default=None)

        if not self.secret_key:
            raise Error("Paystack secret key not configured", 500)
        if not self.public_key:
            raise Error("Paystack public key not configured", 500)

        self.http_service = HttpService(
            timeout=30.0,
            max_retries=3,
            retry_delay=1.0,
            backoff_factor=2.0,
        )

    def verify_webhook_signature(
        self, raw_payload: bytes, signature: Optional[str]
    ) -> bool:
        """
        Verify Paystack webhook signature using SHA512 HMAC.
        """
        if not signature or not self.secret_key:
            return False

        expected_signature = hmac.new(
            self.secret_key.encode("utf-8"),
            raw_payload,
            hashlib.sha512,
        ).hexdigest()
        return hmac.compare_digest(expected_signature, signature)

    async def make_request(
        self,
        endpoint: str,
        method: str = "POST",
        payload: Optional[Dict[str, Any]] = None,
        error_message: str = "Paystack request failed",
    ) -> Dict[str, Any]:
        """
        Make a request to Paystack API.
        """
        url = f"{self.base_url}{endpoint}"
        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

        try:
            if method.upper() == "GET":
                data = await self.http_service.get_json(url, headers=headers)
            else:
                data = await self.http_service.post_json(
                    url, json=payload or {}, headers=headers
                )

            if not data.get("status"):
                raise Error(
                    f"{error_message}: {data.get('message', 'Unknown error')}",
                    400,
                )

            return data["data"]

        except httpx.HTTPStatusError as e:
            error_text = "Unknown error"
            try:
                if hasattr(e, "response") and e.response:
                    error_text = e.response.text
                    try:
                        error_data = e.response.json()
                        error_text = error_data.get("message", error_text)
                    except:
                        pass
            except:
                pass
            logger.debug(f"Paystack HTTP error: {error_text}")
            raise Error(f"{error_message}: {error_text}", 400)
        except Exception as e:
            logger.debug(f"Paystack error: {str(e)}")
            raise Error(f"{error_message}: {str(e)}", 500)

    async def initialize_transaction(
        self,
        email: str,
        amount: float,
        reference: str,
        metadata: Optional[Dict[str, Any]] = None,
        callback_url: Optional[str] = None,
        currency: str = "NGN",
        split_code: Optional[str] = None,
        plan: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Initialize a payment transaction with Paystack
        """
        payload = {
            "email": email,
            "amount": int(
                amount * 100
            ),  # Convert to kobo (smallest currency unit)
            "reference": reference,
            "currency": currency,
            "callback_url": callback_url or self.callback_url,
            "metadata": metadata or {},
        }

        if split_code:
            payload["split_code"] = split_code
        
        if plan:
            payload["plan"] = plan

        data = await self.make_request(
            "/transaction/initialize",
            method="POST",
            payload=payload,
            error_message="Payment initialization failed",
        )

        return {
            "authorization_url": data["authorization_url"],
            "access_code": data["access_code"],
            "reference": data["reference"],
        }

    async def create_subaccount(
        self,
        business_name: str,
        bank_code: str,
        account_number: str,
        percentage_charge: float = 0.0,
        description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a Paystack subaccount for split payments.
        """
        payload = {
            "business_name": business_name,
            "settlement_bank": bank_code,
            "account_number": account_number,
            "percentage_charge": percentage_charge,
        }

        if description:
            payload["description"] = description

        return await self.make_request(
            "/subaccount",
            method="POST",
            payload=payload,
            error_message="Subaccount creation failed",
        )

    async def create_split(
        self,
        name: str,
        type: str = "percentage",  # 'percentage' or 'flat'
        currency: str = "NGN",
        subaccounts: List[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Create a Paystack split configuration.
        """
        payload = {
            "name": name,
            "type": type,
            "currency": currency,
            "subaccounts": subaccounts or [],
        }

        return await self.make_request(
            "/split",
            method="POST",
            payload=payload,
            error_message="Split creation failed",
        )

    async def get_split(self, split_id: str) -> Dict[str, Any]:
        """Get Paystack split details."""
        return await self.make_request(
            f"/split/{split_id}",
            method="GET",
            error_message="Split fetch failed",
        )

    async def add_subaccount_to_split(
        self, split_id: str, subaccount: str, share: float
    ) -> Dict[str, Any]:
        """
        Add a subaccount to an existing split.
        """
        payload = {
            "subaccount": subaccount,
            "share": float(share),
        }

        url = f"{self.base_url}/split/{split_id}/subaccount/add"
        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

        try:
            data = await self.http_service.post_json(
                url, json=payload, headers=headers
            )

            if not data.get("status"):
                raise Error(
                    f"Add subaccount to split failed: {data.get('message', 'Unknown error')}",
                    400,
                )

            return data["data"]

        except httpx.HTTPStatusError as e:
            error_text = "Unknown error"
            try:
                if hasattr(e, "response") and e.response:
                    error_text = e.response.text
                    try:
                        error_data = e.response.json()
                        error_text = error_data.get("message", error_text)
                    except:
                        pass
            except:
                pass
            logger.debug(f"Paystack HTTP error: {error_text}")
            raise Error(f"Add subaccount to split failed: {error_text}", 400)
        except Exception as e:
            logger.debug(f"Paystack error: {str(e)}")
            raise Error(f"Add subaccount to split failed: {str(e)}", 500)

    async def remove_subaccount_from_split(
        self, split_id: str, subaccount: str
    ) -> Dict[str, Any]:
        """
        Remove a subaccount from a split.
        """
        payload = {"subaccount": subaccount}

        url = f"{self.base_url}/split/{split_id}/subaccount/remove"
        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

        try:
            data = await self.http_service.post_json(
                url, json=payload, headers=headers
            )

            if not data.get("status"):
                raise Error(
                    f"Remove subaccount from split failed: {data.get('message', 'Unknown error')}",
                    400,
                )

            return data["data"]

        except httpx.HTTPStatusError as e:
            error_text = "Unknown error"
            try:
                if hasattr(e, "response") and e.response:
                    error_text = e.response.text
                    try:
                        error_data = e.response.json()
                        error_text = error_data.get("message", error_text)
                    except:
                        pass
            except:
                pass
            logger.debug(f"Paystack HTTP error: {error_text}")
            raise Error(f"Remove subaccount from split failed: {error_text}", 400)
        except Exception as e:
            logger.debug(f"Paystack error: {str(e)}")
            raise Error(f"Remove subaccount from split failed: {str(e)}", 500)

    async def update_split(
        self,
        split_id: str,
        name: Optional[str] = None,
        bearer_type: Optional[str] = None,
        active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Update a Paystack split configuration.
        
        Note: Paystack's update API does not support updating subaccounts.
        If subaccounts need to change, create a new split instead.
        """
        payload = {}
        if name:
            payload["name"] = name
        if bearer_type:
            payload["bearer_type"] = bearer_type
        if active is not None:
            payload["active"] = active

        if not payload:
            raise Error("At least one field must be provided for update", 400)

        url = f"{self.base_url}/split/{split_id}"
        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

        try:
            data = await self.http_service.put_json(
                url, json=payload, headers=headers
            )

            if not data.get("status"):
                raise Error(
                    f"Split update failed: {data.get('message', 'Unknown error')}",
                    400,
                )

            return data["data"]

        except httpx.HTTPStatusError as e:
            error_text = "Unknown error"
            try:
                if hasattr(e, "response") and e.response:
                    error_text = e.response.text
                    try:
                        error_data = e.response.json()
                        error_text = error_data.get("message", error_text)
                    except:
                        pass
            except:
                pass
            logger.debug(f"Paystack HTTP error: {error_text}")
            raise Error(f"Split update failed: {error_text}", 400)
        except Exception as e:
            logger.debug(f"Paystack error: {str(e)}")
            raise Error(f"Split update failed: {str(e)}", 500)

    async def get_subaccount(self, subaccount_code: str) -> Dict[str, Any]:
        """Get Paystack subaccount details."""
        return await self.make_request(
            f"/subaccount/{subaccount_code}",
            method="GET",
            error_message="Subaccount fetch failed",
        )

    async def update_subaccount(
        self,
        subaccount_code: str,
        active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Update a Paystack subaccount."""
        payload = {}
        if active is not None:
            payload["active"] = active

        if not payload:
            raise Error("At least one field must be provided for update", 400)

        url = f"{self.base_url}/subaccount/{subaccount_code}"
        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

        try:
            data = await self.http_service.put_json(
                url, json=payload, headers=headers
            )

            if not data.get("status"):
                raise Error(
                    f"Subaccount update failed: {data.get('message', 'Unknown error')}",
                    400,
                )

            return data["data"]

        except httpx.HTTPStatusError as e:
            error_text = "Unknown error"
            try:
                if hasattr(e, "response") and e.response:
                    error_text = e.response.text
                    try:
                        error_data = e.response.json()
                        error_text = error_data.get("message", error_text)
                    except:
                        pass
            except:
                pass
            logger.debug(f"Paystack HTTP error: {error_text}")
            raise Error(f"Subaccount update failed: {error_text}", 400)
        except Exception as e:
            logger.debug(f"Paystack error: {str(e)}")
            raise Error(f"Subaccount update failed: {str(e)}", 500)

    async def verify_transaction(self, reference: str) -> Dict[str, Any]:
        """
        Verify a payment transaction with Paystack
        """
        transaction_data = await self.make_request(
            f"/transaction/verify/{reference}",
            method="GET",
            error_message="Payment verification failed",
        )

        return {
            "status": transaction_data["status"],
            "amount": transaction_data["amount"] / 100,  # Convert from kobo
            "currency": transaction_data["currency"],
            "reference": transaction_data["reference"],
            "gateway_response": transaction_data,
            "paid_at": transaction_data.get("paid_at"),
            "customer": transaction_data.get("customer"),
            "authorization": transaction_data.get("authorization"),
        }

    async def get_banks(
        self,
        country: str = "nigeria",
        use_cursor: bool = False,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get list of banks from Paystack.
        """
        endpoint = f"/bank?country={country}"
        if use_cursor:
            endpoint += "&use_cursor=true"

        banks = await self.make_request(
            endpoint,
            method="GET",
            error_message="Failed to fetch banks",
        )

        if isinstance(banks, dict):
            banks = banks.get("data", [])

        if not isinstance(banks, list):
            banks = []

        if search:
            search_lower = search.lower()
            banks = [
                bank
                for bank in banks
                if search_lower in bank.get("name", "").lower()
            ]

        return banks

    async def create_plan(
        self,
        name: str,
        amount: float,
        interval: str = "annually",
        currency: str = "NGN",
        description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a Paystack plan for recurring subscriptions.
        """
        payload = {
            "name": name,
            "amount": int(amount * 100),  # Convert to kobo
            "interval": interval,
            "currency": currency,
        }
        
        if description:
            payload["description"] = description

        return await self.make_request(
            "/plan",
            method="POST",
            payload=payload,
            error_message="Plan creation failed",
        )

    async def get_plan(self, plan_code: str) -> Dict[str, Any]:
        """Get Paystack plan details by plan code."""
        return await self.make_request(
            f"/plan/{plan_code}",
            method="GET",
            error_message="Plan fetch failed",
        )

    async def list_all(
        self, endpoint: str, params: Optional[Dict[str, Any]] = None, max_pages: int = 50
    ) -> List[Dict[str, Any]]:
        """Every item of a paginated Paystack list (transactions, settlements...)."""
        headers = {"Authorization": f"Bearer {self.secret_key}", "Content-Type": "application/json"}
        items: List[Dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            query = urllib.parse.urlencode({**(params or {}), "perPage": 100, "page": page})
            data = await self.http_service.get_json(f"{self.base_url}{endpoint}?{query}", headers=headers)
            if not data.get("status"):
                raise Error(f"Paystack: {data.get('message', 'request failed')}", 502)
            batch = data.get("data") or []
            items.extend(batch)
            page_count = int((data.get("meta") or {}).get("pageCount") or 1)
            if not batch or page >= page_count:
                break
        return items

    async def list_plans(
        self,
        per_page: int = 50,
        page: int = 1,
        status: Optional[str] = None,
        interval: Optional[str] = None,
        amount: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        List all Paystack plans with optional filters.
        Returns a dict with 'data' (list of plans) and 'meta' (pagination info).
        """
        params = {
            "perPage": per_page,
            "page": page,
        }
        
        if status:
            params["status"] = status
        if interval:
            params["interval"] = interval
        if amount is not None:
            params["amount"] = int(amount * 100)  # Convert to kobo

        query_string = "&".join([f"{k}={v}" for k, v in params.items()])
        endpoint = f"/plan?{query_string}"
        url = f"{self.base_url}{endpoint}"
        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

        try:
            data = await self.http_service.get_json(url, headers=headers)

            if not data.get("status"):
                raise Error(
                    f"Failed to list plans: {data.get('message', 'Unknown error')}",
                    400,
                )

            return {
                "data": data.get("data", []),
                "meta": data.get("meta", {}),
            }

        except httpx.HTTPStatusError as e:
            error_text = "Unknown error"
            try:
                if hasattr(e, "response") and e.response:
                    error_text = e.response.text
                    try:
                        error_data = e.response.json()
                        error_text = error_data.get("message", error_text)
                    except:
                        pass
            except:
                pass
            logger.debug(f"Paystack HTTP error: {error_text}")
            raise Error(f"Failed to list plans: {error_text}", 400)
        except Exception as e:
            logger.debug(f"Paystack error: {str(e)}")
            raise Error(f"Failed to list plans: {str(e)}", 500)

    async def create_customer(
        self,
        email: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a Paystack customer.
        """
        payload = {
            "email": email,
        }
        
        if first_name:
            payload["first_name"] = first_name
        if last_name:
            payload["last_name"] = last_name
        if phone:
            payload["phone"] = phone

        return await self.make_request(
            "/customer",
            method="POST",
            payload=payload,
            error_message="Customer creation failed",
        )

    async def get_customer(self, customer_code: str) -> Dict[str, Any]:
        """Get Paystack customer details by customer code."""
        return await self.make_request(
            f"/customer/{customer_code}",
            method="GET",
            error_message="Customer fetch failed",
        )

    async def create_subscription(
        self,
        customer: str,
        plan: str,
        authorization: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a Paystack subscription.
        """
        payload = {
            "customer": customer,
            "plan": plan,
        }
        
        if authorization:
            payload["authorization"] = authorization

        return await self.make_request(
            "/subscription",
            method="POST",
            payload=payload,
            error_message="Subscription creation failed",
        )

    async def get_subscription(self, subscription_code: str) -> Dict[str, Any]:
        """Get Paystack subscription details by subscription code."""
        return await self.make_request(
            f"/subscription/{subscription_code}",
            method="GET",
            error_message="Subscription fetch failed",
        )

    async def disable_subscription(self, subscription_code: str) -> Dict[str, Any]:
        """Stop a Paystack subscription from renewing. Paystack needs the
        subscription's email_token, which the fetch call returns."""
        details = await self.get_subscription(subscription_code) or {}
        # make_request already unwraps Paystack's {"data": ...} envelope;
        # accept either shape.
        data = details.get("data") if isinstance(details.get("data"), dict) else details
        status = str(data.get("status") or "").strip().lower()
        if status in {"cancelled", "complete", "completed", "non-renewing", "disabled"}:
            # Already not renewing: nothing to disable.
            return {"code": subscription_code, "status": status, "already_inactive": True}
        token = data.get("email_token")
        if not token:
            raise Error("Subscription email token unavailable", 502)
        return await self.make_request(
            "/subscription/disable",
            method="POST",
            payload={"code": subscription_code, "token": token},
            error_message="Subscription disable failed",
        )

    async def update_plan(
        self,
        plan_code: str,
        name: Optional[str] = None,
        amount: Optional[float] = None,
        status: Optional[str] = None,  # 'active' or 'archived'
    ) -> Dict[str, Any]:
        """
        Update a Paystack plan.
        """
        payload = {}
        if name:
            payload["name"] = name
        if amount is not None:
            payload["amount"] = int(amount * 100)  # Convert to kobo
        if status:
            payload["status"] = status

        if not payload:
            raise Error("At least one field must be provided for update", 400)

        url = f"{self.base_url}/plan/{plan_code}"
        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

        try:
            data = await self.http_service.put_json(
                url, json=payload, headers=headers
            )

            if not data.get("status"):
                raise Error(
                    f"Plan update failed: {data.get('message', 'Unknown error')}",
                    400,
                )

            return data["data"]

        except httpx.HTTPStatusError as e:
            error_text = "Unknown error"
            try:
                if hasattr(e, "response") and e.response:
                    error_text = e.response.text
                    try:
                        error_data = e.response.json()
                        error_text = error_data.get("message", error_text)
                    except:
                        pass
            except:
                pass
            logger.debug(f"Paystack HTTP error: {error_text}")
            raise Error(f"Plan update failed: {error_text}", 400)
        except Exception as e:
            logger.debug(f"Paystack error: {str(e)}")
            raise Error(f"Plan update failed: {str(e)}", 500)


class Payment(BaseManager):
    """Payment management service"""

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.paystack = PaystackService()
        self.apple_iap = AppleIAPService()
        self.apple_notification_verifier = AppleNotificationVerifier()
        self.dashboard_realtime = dashboard_realtime_service

    @asynccontextmanager
    async def _atomic(self):
        """A transaction, or a SAVEPOINT when already inside one, so an
        expected failure (e.g. a unique violation) can be caught without
        aborting the caller's transaction."""
        conn = current_connection.get(None)
        if conn is not None and hasattr(conn, "transaction"):
            async with conn.transaction():
                yield conn
            return
        async with self.db.transaction() as tx:
            yield tx

    @staticmethod
    def _first_row(result: Any) -> Optional[Dict[str, Any]]:
        if isinstance(result, dict) and "data" in result:
            return result["data"][0] if result["data"] else None
        if isinstance(result, list):
            return result[0] if result else None
        if isinstance(result, dict):
            return result
        return None

    @staticmethod
    def _normalize_manual_target_type(value: Optional[str]) -> str:
        normalized = str(value or "").strip().lower()
        aliases = {
            "tee_time": "tee_time_booking",
            "tee_time_booking": "tee_time_booking",
            "tee-time": "tee_time_booking",
            "tee-time-booking": "tee_time_booking",
            "membership": "membership",
            "subscription": "membership",
            "account_membership": "membership",
            "tournament": "tournament_registration",
            "tournament_registration": "tournament_registration",
            "tournament-registration": "tournament_registration",
            "green_fee": "round_participant",
            "green-fee": "round_participant",
            "round_participant": "round_participant",
            "round-participant": "round_participant",
        }
        return aliases.get(normalized, normalized)

    async def _resolve_account_by_identifier(
        self,
        account_id: Optional[str] = None,
        tybid: Optional[str] = None,
    ) -> Dict[str, Any]:
        account = None
        if account_id:
            account = self._first_row(
                await self.get_data("accounts", filters={"id": str(account_id)})
            )
        if not account and tybid:
            account = self._first_row(
                await self.get_data("accounts", filters={"tybid": str(tybid)})
            )
        if not account:
            raise Error(
                "Unable to resolve account. Provide a valid account_id or tybid.",
                404,
            )
        return account

    async def _resolve_or_create_guest_account(
        self,
        *,
        account_id: Optional[str] = None,
        tybid: Optional[str] = None,
        email: Optional[str] = None,
        phone_number: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        if account_id or tybid:
            return await self._resolve_account_by_identifier(
                account_id=account_id, tybid=tybid
            )

        account_manager = AccountManager(self.db)
        normalized_email = str(email or "").strip().lower()
        normalized_phone = str(phone_number or "").strip()

        if normalized_email:
            account = await account_manager.get_account_by_email(normalized_email)
            if account:
                return account
        if normalized_phone:
            account = await account_manager.get_account_by_phone(normalized_phone)
            if account:
                return account

        if first_name and last_name and (normalized_phone or normalized_email):
            created = await account_manager.create_guest_account(
                {
                    "first_name": first_name,
                    "last_name": last_name,
                    "phone_number": normalized_phone or None,
                    "email": normalized_email or None,
                    "send_welcome_email": bool(normalized_email),
                }
            )
            account = await account_manager.get_account(str(created["id"]))
            if account:
                return account

        raise Error(
            "Unable to resolve account. Provide a valid account_id or tybid, or supply guest details with phone_number or email.",
            404,
        )

    @staticmethod
    def _extract_payment_metadata(
        payment_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        payment_metadata_raw = payment_data.get("metadata")
        payment_metadata: Dict[str, Any] = {}
        if payment_metadata_raw:
            if isinstance(payment_metadata_raw, str):
                try:
                    parsed = json.loads(payment_metadata_raw)
                    if isinstance(parsed, dict):
                        payment_metadata = parsed
                except (json.JSONDecodeError, TypeError) as e:
                    logger.warning(
                        "Failed to parse metadata as JSON for payment %s: %s",
                        payment_data.get("id"),
                        e,
                    )
            elif isinstance(payment_metadata_raw, dict):
                payment_metadata = payment_metadata_raw
            else:
                logger.warning(
                    "Metadata is not string or dict for payment %s: %s",
                    payment_data.get("id"),
                    type(payment_metadata_raw),
                )
        return payment_metadata

    async def _generate_qr_code_for_payment(
        self,
        payment_data: Dict[str, Any],
        *,
        fallback_payment_type: str = "general",
    ) -> Optional[str]:
        payment_type_code = None
        payment_type_id = payment_data.get("payment_type_id")
        if payment_type_id:
            payment_type = await self.get_data(
                "payment_types", filters={"id": payment_type_id}, enrich=False
            )
            if payment_type:
                payment_type_data = (
                    payment_type["data"][0]
                    if isinstance(payment_type, dict) and "data" in payment_type
                    else payment_type
                )
                payment_type_code = (
                    payment_type_data.get("code") if payment_type_data else None
                )

        payment_metadata = self._extract_payment_metadata(payment_data)
        related_id = (
            payment_metadata.get("booking_id")
            or payment_metadata.get("participant_id")
            or payment_metadata.get("membership_id")
            or payment_metadata.get("registration_id")
            or payment_metadata.get("round_id")
            or payment_metadata.get("tee_time_id")
        )
        verification_url = None
        try:
            base_url = await self._build_paystack_callback_url(
                await self._resolve_payment_flow_key(payment_metadata),
                str(payment_data.get("reference") or ""),
            )
            if base_url:
                verification_url = base_url
        except Exception:
            verification_url = None

        return generate_payment_qr_code(
            payment_id=str(payment_data.get("id")),
            payment_reference=str(payment_data.get("reference") or ""),
            payment_type=payment_type_code or fallback_payment_type,
            related_id=str(related_id) if related_id else None,
            amount=float(payment_data.get("amount", 0) or 0),
            metadata=payment_metadata,
            verification_url=verification_url,
        )

    async def create_external_payment(
        self,
        amount: float,
        email: str,
        gateway_name: str,
        method: str,
        currency: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        payment_type_id: Optional[str] = None,
        account_allocations: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        if currency is None:
            try:
                payment_settings = await settings_service.get_payment_settings()
                currency = payment_settings.get("payment_currency", "NGN")
            except Exception:
                currency = "NGN"

        if amount is None or float(amount) <= 0:
            raise Error("Invalid payment amount", 400)

        async with self.db.transaction():
            gateway = await self.get_data(
                "payment_gateways", filters={"name": gateway_name}
            )
            if not gateway or not gateway.get("data"):
                gateway_result = await self.create_data(
                    "payment_gateways",
                    {
                        "name": gateway_name,
                        "description": f"{gateway_name.title()} payment gateway",
                        "is_active": True,
                    },
                )
                gateway_id = (
                    gateway_result.get("id")
                    if isinstance(gateway_result, dict)
                    else gateway_result[0].get("id")
                )
            else:
                gateway_id = gateway["data"][0]["id"]

            reference = f"PAY_{uuid.uuid4().hex[:12].upper()}"

            payment_result = await self.create_data(
                "payments",
                {
                    "reference": reference,
                    "gateway_id": gateway_id,
                    "amount": Decimal(str(amount)).quantize(Decimal("0.01")),
                    "currency": currency,
                    "status": "pending",
                    "method": method,
                    "payment_type_id": payment_type_id,
                    "metadata": {**(metadata or {}), "email": email},
                },
            )
            payment_id = (
                payment_result.get("id")
                if isinstance(payment_result, dict)
                else payment_result[0].get("id")
            )

            if account_allocations:
                from src.modules.payment.manager import PaymentAccountManager

                account_manager = PaymentAccountManager(self.db)
                await account_manager.allocate_payment_to_accounts(
                    payment_id, account_allocations
                )
            elif payment_type_id:
                from src.modules.payment.manager import PaymentAccountManager

                account_manager = PaymentAccountManager(self.db)
                default_allocations = await account_manager.get_default_allocations_for_payment_type(
                    payment_type_id=payment_type_id
                )
                if default_allocations:
                    await account_manager.allocate_payment_to_accounts(
                        payment_id, default_allocations
                    )

        payment_detail = await self.get_data("payments", filters={"id": payment_id})
        response = {
            "payment_id": payment_id,
            "payment_reference": reference,
            "amount": amount,
            "currency": currency,
            "status": "pending",
        }
        if payment_detail and payment_detail.get("data"):
            response["payment"] = payment_detail["data"][0]
        return await self.enrich_references(response)

    async def verify_apple_iap_payment(
        self,
        payment_id: str,
        receipt_data: str,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        # expected_* still arrive from older clients; bundle and products come
        # from server config only (AppleIAPService), so they are ignored here.
        payment_result = await self.get_data("payments", filters={"id": payment_id})
        if not payment_result or not payment_result.get("data"):
            raise Error("Payment not found", 404)

        payment_data = payment_result["data"][0]
        if str(payment_data.get("method") or "").strip().lower() != "apple_iap":
            raise Error("This payment can't be paid with an Apple receipt", 400)
        settled = await self._settled_payment_response(payment_data)
        if settled is not None:
            return settled

        verification = await self.apple_iap.verify_receipt(receipt_data=receipt_data)
        transaction_id = str(verification["transaction_id"])

        metadata = payment_data.get("metadata") or {}
        if isinstance(metadata, str):
            import json

            try:
                metadata = json.loads(metadata)
            except (TypeError, ValueError):
                metadata = {}

        metadata = {
            **metadata,
            "apple_iap_environment": verification.get("environment"),
            "apple_iap_product_id": verification.get("product_id"),
            "apple_iap_transaction_id": transaction_id,
            "apple_iap_original_transaction_id": verification.get(
                "original_transaction_id"
            ),
        }

        async with send_after_commit(), self.db.transaction():
            # One Apple transaction settles one payment: serialise on the
            # transaction id, then refuse it if another payment already used it.
            await self.db.select(
                "SELECT pg_advisory_xact_lock(hashtext($1))",
                (f"apple_iap:{transaction_id}",),
            )
            locked_rows = await self.db.select(
                "SELECT * FROM payments WHERE id = $1 FOR UPDATE", (payment_id,)
            )
            if locked_rows:
                settled = await self._settled_payment_response(dict(locked_rows[0]))
                if settled is not None:
                    return settled
            reused = await self.db.select(
                "SELECT id FROM payments WHERE gateway_transaction_id = $1 AND id <> $2 LIMIT 1",
                (transaction_id, payment_id),
            )
            if reused:
                logger.warning(
                    f"Apple transaction {transaction_id} replayed for payment {payment_id}"
                )
                raise Error("This Apple purchase has already been used", 409)

            await self.update_data(
                "payments",
                payment_id,
                {
                    "status": PAYMENT_STATUS_SUCCESS,
                    "gateway_transaction_id": transaction_id,
                    "paid_at": verification.get("purchase_date"),
                    "gateway_response": verification.get("raw_response"),
                    "metadata": metadata,
                },
            )

            refreshed = await self.get_data("payments", filters={"id": payment_id})
            updated_payment = (
                refreshed["data"][0] if refreshed and refreshed.get("data") else payment_data
            )
            await self._update_related_records_after_payment(
                payment_id, PAYMENT_STATUS_SUCCESS, None, updated_payment
            )
        await self._push_dashboard_refresh(["payments", "overview", "revenue"])
        return {
            "status": PAYMENT_STATUS_SUCCESS,
            "payment": await self.enrich_references(updated_payment),
            "verification": verification,
        }

    async def _settled_payment_response(
        self, payment_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """The payment as-is when it is already held (refund/reversal) or
        settled, so no verification can resurrect or re-run it; else None."""
        current_status = str(payment_data.get("status") or "").strip().lower()
        if current_status in PAYMENT_HELD_STATUSES:
            enriched = await self.enrich_references(dict(payment_data))
            enriched["status"] = current_status
            return enriched
        if is_payment_successful(current_status):
            enriched = await self.enrich_references(dict(payment_data))
            enriched["status"] = payment_status_for_wire(current_status)
            return enriched
        return None

    async def process_apple_notification(
        self, signed_payload: str
    ) -> Dict[str, Any]:
        if not signed_payload:
            raise Error("signedPayload is required", 400)

        payload = self.apple_notification_verifier.verify_and_decode(
            signed_payload
        )
        notification_uuid = payload.get("notificationUUID")
        notification_type = payload.get("notificationType")
        subtype = payload.get("subtype")
        data = payload.get("data") or {}

        if not notification_uuid:
            raise Error("Apple notification missing notificationUUID", 400)

        existing = await self.get_data(
            "apple_notification_events",
            filters={"notification_uuid": notification_uuid},
            enrich=False,
        )
        if existing:
            return {
                "processed": True,
                "duplicate": True,
                "notification_uuid": notification_uuid,
            }

        transaction_payload = None
        renewal_payload = None
        signed_transaction_info = data.get("signedTransactionInfo")
        signed_renewal_info = data.get("signedRenewalInfo")

        if signed_transaction_info:
            transaction_payload = self.apple_notification_verifier.verify_and_decode(
                signed_transaction_info
            )
        if signed_renewal_info:
            renewal_payload = self.apple_notification_verifier.verify_and_decode(
                signed_renewal_info
            )

        original_transaction_id = None
        if transaction_payload:
            original_transaction_id = transaction_payload.get(
                "originalTransactionId"
            )
        if not original_transaction_id and renewal_payload:
            original_transaction_id = renewal_payload.get(
                "originalTransactionId"
            )

        event = await self.create_data(
            "apple_notification_events",
            {
                "notification_uuid": notification_uuid,
                "notification_type": notification_type,
                "subtype": subtype,
                "original_transaction_id": original_transaction_id,
                "signed_payload": signed_payload,
                "decoded_payload": payload,
                "processed": False,
            },
        )
        event_id = event.get("id") if isinstance(event, dict) else event[0].get("id")

        try:
            await self._apply_apple_subscription_event(
                notification_type=notification_type,
                subtype=subtype,
                transaction_payload=transaction_payload,
                renewal_payload=renewal_payload,
            )
            await self.update_data(
                "apple_notification_events",
                event_id,
                {
                    "processed": True,
                    "processed_at": datetime.utcnow(),
                    "processing_error": None,
                },
            )
            await self._push_dashboard_refresh(
                ["memberships", "payments", "overview", "revenue"]
            )
        except Exception as exc:
            await self.update_data(
                "apple_notification_events",
                event_id,
                {
                    "processed": False,
                    "processed_at": datetime.utcnow(),
                    "processing_error": str(exc),
                },
            )
            raise

        return {
            "processed": True,
            "duplicate": False,
            "notification_uuid": notification_uuid,
            "notification_type": notification_type,
            "subtype": subtype,
            "original_transaction_id": original_transaction_id,
        }

    async def _apply_apple_subscription_event(
        self,
        notification_type: Optional[str],
        subtype: Optional[str],
        transaction_payload: Optional[Dict[str, Any]],
        renewal_payload: Optional[Dict[str, Any]],
    ) -> None:
        original_transaction_id = None
        if transaction_payload:
            original_transaction_id = transaction_payload.get(
                "originalTransactionId"
            )
        if not original_transaction_id and renewal_payload:
            original_transaction_id = renewal_payload.get(
                "originalTransactionId"
            )
        if not original_transaction_id:
            return

        membership = await self.get_data(
            "account_memberships",
            filters={"apple_original_transaction_id": original_transaction_id},
            enrich=False,
        )
        if not membership:
            if notification_type == "SUBSCRIBED":
                # Apple subscriptions are no longer sold (only legacy,
                # already-linked subscriptions keep renewing). A brand-new
                # App Store purchase is never activated; staff refund it
                # through Apple.
                await self._notify_staff(
                    notification_type="apple_membership_purchase_rejected",
                    title="New Apple membership purchase not activated",
                    message=(
                        "An Apple in-app membership purchase arrived, but memberships are "
                        "no longer sold through Apple. It was not activated; the customer "
                        "should be refunded through Apple. Original transaction "
                        f"{original_transaction_id}."
                    ),
                    data={
                        "original_transaction_id": original_transaction_id,
                        "subtype": subtype,
                        "product_id": (transaction_payload or {}).get("productId"),
                    },
                    idempotency_key=f"apple_membership_purchase_rejected:{original_transaction_id}",
                )
            return

        # Memberships run for calendar years (see
        # src/modules/membership/period.py). Apple's own expiry is recorded
        # only in apple_expires_at (for renewal checks); it never rewrites
        # end_date/renewal_date. A paid renewal creates/activates the covered
        # year's row instead.
        from src.modules.membership.active import _as_date, club_today

        expires_dt = None
        purchase_dt = None
        if transaction_payload:
            expires_dt = iso_ms_to_datetime(transaction_payload.get("expiresDate"))
            purchase_dt = iso_ms_to_datetime(transaction_payload.get("purchaseDate"))
        auto_renew_status = None
        if renewal_payload and renewal_payload.get("autoRenewStatus") is not None:
            auto_renew_status = bool(int(renewal_payload.get("autoRenewStatus")))

        renewal_types = {
            "SUBSCRIBED",
            "DID_RENEW",
            "DID_RECOVER",
            "OFFER_REDEEMED",
            "INTERACTIVE_RENEWAL",
        }
        # Money returned to the customer: the membership it paid for ends.
        revoked_types = {"REVOKE", "REFUND"}

        today = club_today()
        row_start = _as_date(membership.get("start_date"))
        row_end = _as_date(membership.get("end_date"))
        current_status = str(membership.get("status") or "").strip().lower()

        update_payload: Dict[str, Any] = {}
        if notification_type in revoked_types:
            update_payload["status"] = "expired"
            if membership.get("payment_id"):
                # A 1-November joiner's payment also created next year's
                # (bonus) row, linked by payment_id only: the refund ends it too.
                await self.db.select(
                    """
                    UPDATE account_memberships
                    SET status = 'expired', updated_at = CURRENT_TIMESTAMP
                    WHERE payment_id = $1 AND id <> $2
                      AND LOWER(COALESCE(status, '')) IN ('active', 'paid', 'pending')
                    RETURNING id
                    """,
                    (str(membership["payment_id"]), str(membership["id"])),
                )
        elif notification_type == "EXPIRED":
            # Apple stopped billing. The calendar-year row still runs to its
            # own end_date; only a row already past it is marked expired.
            if row_end is not None and row_end < today and current_status == "active":
                update_payload["status"] = "expired"
        elif notification_type == "DID_CHANGE_RENEWAL_STATUS":
            if subtype == "AUTO_RENEW_DISABLED":
                update_payload["auto_renewal"] = False
            elif subtype == "AUTO_RENEW_ENABLED":
                update_payload["auto_renewal"] = True

        apple_fields: Dict[str, Any] = {}
        if expires_dt:
            apple_fields["apple_expires_at"] = expires_dt
        if auto_renew_status is not None:
            apple_fields["apple_auto_renew_status"] = auto_renew_status
            update_payload["auto_renewal"] = auto_renew_status
        if transaction_payload:
            apple_fields["apple_product_id"] = transaction_payload.get("productId")
            apple_fields["apple_environment"] = transaction_payload.get("environment")

        is_initial_buy = notification_type == "SUBSCRIBED" and subtype == "INITIAL_BUY"
        if notification_type in renewal_types and not is_initial_buy:
            # (The initial purchase is activated by the receipt confirmation.)
            renewal_date = club_today(purchase_dt) if purchase_dt else today
            if (
                current_status != "active"
                and row_start is not None
                and row_end is not None
                and row_start <= renewal_date <= row_end
            ):
                # e.g. re-subscribed after a refund within the same year.
                update_payload["status"] = "active"
            else:
                created = await self._create_apple_renewal_row(
                    membership,
                    original_transaction_id,
                    renewal_date,
                    {**apple_fields, "auto_renewal": update_payload.get("auto_renewal")},
                )
                if created:
                    return

        update_payload.update(apple_fields)
        if update_payload:
            await self.update_data(
                "account_memberships", membership["id"], update_payload
            )

    async def _create_apple_renewal_row(
        self,
        membership: Dict[str, Any],
        original_transaction_id: str,
        renewal_date: date,
        apple_fields: Dict[str, Any],
    ) -> Optional[str]:
        """An Apple auto-renewal paid for a calendar year the member is not
        yet covered for: create that year's active row (1 Jan - 31 Dec) and
        move the App Store subscription link onto it, so later events find
        the current row. Earlier rows are left as history. Returns the new
        row id, or None when the person is already covered."""
        from src.modules.membership.period import (
            apple_renewal_period,
            get_active_rows,
            insert_active_membership_row,
        )

        account_id = str(membership.get("account_id"))
        rows = await get_active_rows(self.db, account_id, renewal_date)
        period = apple_renewal_period(renewal_date, rows)
        if not period:
            return None
        auto_renewal = apple_fields.pop("auto_renewal", None)
        if auto_renewal is None:
            auto_renewal = bool(membership.get("auto_renewal", True))
        async with self.db.transaction():
            await self.db.select(
                """
                UPDATE account_memberships
                SET apple_original_transaction_id = NULL, updated_at = CURRENT_TIMESTAMP
                WHERE id = $1
                RETURNING id
                """,
                (str(membership["id"]),),
            )
            # The insert runs in a SAVEPOINT: when the period row already
            # exists the unique index rejects it, and insert_active_membership_row
            # swallows that error -- rolling the savepoint back (by raising
            # out of it) keeps this transaction usable for the relink below.
            new_id = None
            try:
                async with self._atomic():
                    new_id = await insert_active_membership_row(
                        self.db,
                        account_id=account_id,
                        membership_plan_id=str(membership.get("membership_plan_id")),
                        start=period[0],
                        end=period[1],
                        auto_renewal=bool(auto_renewal),
                        extra={
                            "apple_original_transaction_id": original_transaction_id,
                            **{k: v for k, v in apple_fields.items() if v is not None},
                        },
                    )
                    if not new_id:
                        raise _RollbackSavepoint()
            except _RollbackSavepoint:
                new_id = None
            except Exception as exc:
                if not _is_unique_violation(exc):
                    raise
                new_id = None
            if not new_id:
                # A row for that period already exists: keep the link where
                # it was rather than orphaning the subscription.
                await self.db.select(
                    """
                    UPDATE account_memberships
                    SET apple_original_transaction_id = $2, updated_at = CURRENT_TIMESTAMP
                    WHERE id = $1
                    RETURNING id
                    """,
                    (str(membership["id"]), original_transaction_id),
                )
                return None
        try:
            from src.services.notification import NotificationService

            await run_after_commit(
                NotificationService().publish_user_notification,
                user_id=account_id,
                notification_type="membership_activated",
                title="Membership renewed",
                message=f"Your membership has been renewed for {period[0].year}.",
                data={
                    "membership_id": new_id,
                    "membership_status": "Active",
                    "start_date": period[0].isoformat(),
                    "end_date": period[1].isoformat(),
                },
                send_email=True,
                idempotency_key=f"membership_activated:{new_id}:apple_renewal",
            )
        except Exception as exc:
            logger.error(f"Failed to notify Apple membership renewal {new_id}: {exc}")
        return new_id

    async def _push_dashboard_refresh(
        self, sections: Optional[List[str]] = None
    ) -> None:
        # Deferred until commit inside a webhook/verify transaction.
        await run_after_commit(self._push_dashboard_refresh_now, sections)

    async def _push_dashboard_refresh_now(
        self, sections: Optional[List[str]] = None
    ) -> None:
        try:
            await self.dashboard_realtime.publish_update(
                sections
                or ["payments", "overview", "revenue", "tee_time_utilization"]
            )
        except Exception as exc:
            logger.error(f"Failed to publish dashboard refresh: {exc}")

    async def _resolve_payment_flow_key(
        self,
        metadata: Optional[Dict[str, Any]],
    ) -> str:
        md = metadata or {}
        if md.get("payment_type") == "green_fee" or md.get("green_fee_amount") is not None:
            return "green_fee_payment"
        if md.get("booking_id") or md.get("tee_time_id"):
            return "tee_time_payment"
        if md.get("tournament_id") or md.get("registration_type") == "tournament":
            return "tournament_payment"
        if md.get("membership_id") or md.get("membership_plan_id") or md.get("plan_id"):
            return "membership_payment"
        return "general_payment"

    async def _build_paystack_callback_url(
        self,
        flow_key: str,
        reference: str,
    ) -> Optional[str]:
        try:
            general_settings = await settings_service.get_general_settings()
        except Exception:
            general_settings = {}

        env_base = (
            config("APP_BASE_URL", default="")
            or config("PAYMENT_DEEPLINK_RESOLVER_BASE_URL", default="")
            or config("PAYSTACK_REDIRECT_BASE_URL", default="")
            or ""
        ).strip()
        website_link = (general_settings.get("website_link") or "").strip()
        fallback_base = (config("LOGIN_URL", default="") or "").strip()

        base_input = env_base or website_link or fallback_base
        if not base_input:
            return None

        base = base_input.rstrip("/")
        encoded_ref = urllib.parse.quote(reference, safe="")
        encoded_flow = urllib.parse.quote(flow_key, safe="")
        resolver_path = "/api/v1/payments/deeplink/resolve/"
        if base.endswith("/payments/deeplink/resolve") or base.endswith(
            "/payments/deeplink/resolve/"
        ):
            resolver_url = base
        else:
            resolver_url = f"{base}{resolver_path}"
        sep = "&" if "?" in resolver_url else "?"
        return f"{resolver_url}{sep}reference={encoded_ref}&flow={encoded_flow}"

    async def resolve_deeplink_target(
        self,
        payment_reference: str,
        flow: Optional[str] = None,
        status: Optional[str] = None,
    ) -> str:
        payment = await self.get_payment_status_by_reference(payment_reference)
        if not payment:
            raise Error("Payment not found", 404)

        payment_data = payment.get("payment", {})
        payment_status = (status or payment_data.get("status") or "pending").lower()
        metadata = payment_data.get("metadata") or {}
        for _ in range(2):
            if not isinstance(metadata, str):
                break
            try:
                metadata = json.loads(metadata)
            except Exception:
                metadata = {}
                break
        if not isinstance(metadata, dict):
            metadata = {}

        flow_key = flow or await self._resolve_payment_flow_key(metadata)

        general_settings = await settings_service.get_general_settings()
        deeplinks = {}
        if isinstance(general_settings, dict):
            deeplinks = general_settings.get("deeplinks") or {}
        if not isinstance(deeplinks, dict):
            deeplinks = {}

        default_deeplinks = DEFAULT_SETTINGS["general"]["deeplinks"]
        target_base = (
            deeplinks.get(flow_key)
            or deeplinks.get("general_payment")
            or default_deeplinks.get(flow_key)
            or default_deeplinks["general_payment"]
        )
        if not target_base:
            logger.error("No payment deeplink available for flow=%s", flow_key)
            target_base = "tybgolf://payment-callback"

        params = {
            "reference": payment_reference,
            "status": payment_status,
            "flow": flow_key,
        }
        metadata_params = {
            "teeTimeId": metadata.get("tee_time_id"),
            "membershipId": metadata.get("membership_id"),
            "tournamentId": metadata.get("tournament_id"),
            "roundId": metadata.get("round_id"),
        }
        params.update(
            {key: value for key, value in metadata_params.items() if value}
        )
        query = urllib.parse.urlencode(params)
        separator = "&" if "?" in target_base else "?"
        return f"{target_base}{separator}{query}"

    @staticmethod
    def _normalize_scanned_payment_reference(reference: str) -> str:
        raw_reference = str(reference or "").strip()
        if not raw_reference:
            return raw_reference

        decoded_reference = urllib.parse.unquote(raw_reference).strip()
        if not decoded_reference:
            return decoded_reference

        if decoded_reference.startswith("{") and decoded_reference.endswith("}"):
            try:
                payload = json.loads(decoded_reference)
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, dict):
                for key in ("payment_reference", "reference", "trxref"):
                    value = payload.get(key)
                    if value:
                        return str(value).strip()
                verification_url = payload.get("verification_url")
                if verification_url:
                    decoded_reference = str(verification_url).strip()

        parsed_url = urllib.parse.urlparse(decoded_reference)
        if parsed_url.scheme and parsed_url.netloc:
            query_params = urllib.parse.parse_qs(parsed_url.query)
            for key in ("payment_reference", "reference", "trxref"):
                values = query_params.get(key)
                if values:
                    return str(values[0]).strip()

            path_parts = [part for part in parsed_url.path.split("/") if part]
            if path_parts:
                return path_parts[-1].strip()

        return decoded_reference

    async def initialize_payment(
        self,
        amount: float,
        email: str,
        currency: str = None,  # If None, will use settings
        gateway_name: str = "paystack",
        metadata: Optional[Dict[str, Any]] = None,
        callback_url: Optional[str] = None,
        payment_type_id: Optional[str] = None,
        account_allocations: Optional[List[Dict[str, Any]]] = None,
        plan_code: Optional[str] = None,  # Paystack plan code for subscription
    ) -> Dict[str, Any]:
        """
        Create payment record and initialize with Paystack in a single transaction.
        Uses payment currency from system settings if not specified.
        """
        # Get currency from settings if not provided
        if currency is None:
            try:
                payment_settings = await settings_service.get_payment_settings()
                currency = payment_settings.get("payment_currency", "NGN")
            except Exception:
                currency = "NGN"
        
        if amount is None or float(amount) <= 0:
            raise Error("Invalid payment amount", 400)
        async with self.db.transaction():
            gateway = await self.get_data(
                "payment_gateways", filters={"name": gateway_name}
            )

            if not gateway or not gateway.get("data"):
                gateway_data = {
                    "name": gateway_name,
                    "description": f"{gateway_name.title()} payment gateway",
                    "is_active": True,
                }
                gateway_result = await self.create_data(
                    "payment_gateways", gateway_data
                )
                gateway_id = (
                    gateway_result.get("id")
                    if isinstance(gateway_result, dict)
                    else gateway_result[0].get("id")
                )
            else:
                gateway_id = gateway["data"][0]["id"]

            reference = f"PAY_{uuid.uuid4().hex[:12].upper()}"
            flow_key = await self._resolve_payment_flow_key(metadata)
            # Always use backend deeplink resolver for Paystack callbacks so
            # redirect behavior is consistent across environments.
            resolved_callback_url = await self._build_paystack_callback_url(
                flow_key=flow_key,
                reference=reference,
            )
            if callback_url and callback_url != resolved_callback_url:
                logger.info(
                    "Ignoring client callback_url for payment reference=%s. Using resolver callback=%s",
                    reference,
                    resolved_callback_url,
                )

            payment_data = {
                "reference": reference,
                "gateway_id": gateway_id,
                "amount": Decimal(str(amount)).quantize(Decimal("0.01")),
                "currency": currency,
                "status": "pending",
                "payment_type_id": payment_type_id,
                "metadata": metadata or {},
            }

            payment_result = await self.create_data("payments", payment_data)
            payment_id = (
                payment_result.get("id")
                if isinstance(payment_result, dict)
                else payment_result[0].get("id")
            )

            from src.modules.payment.manager import PaymentAccountManager

            account_manager = PaymentAccountManager(self.db)
            default_allocations = []

            # Get Paystack split_code if split rules exist
            split_code = None
            if payment_type_id:
                split_rules = await account_manager.get_split_rules(
                    payment_type_id=payment_type_id, is_active=True
                )
                logger.debug(
                    f"Retrieved split rules for payment_type_id '{payment_type_id}'"
                )
                if split_rules and len(split_rules) > 0:
                    first_rule = split_rules[0]
                    split_code = first_rule.get("paystack_split_code") or first_rule.get("paystackSplitCode")
                    if split_code:
                        logger.info(
                            f"Using split_code '{split_code}' for payment_type_id '{payment_type_id}'"
                        )
                    else:
                        logger.warning(
                            f"Split rules found for payment_type_id '{payment_type_id}' but no paystack_split_code set. "
                            f"Rule ID: {first_rule.get('id')}"
                        )
                else:
                    logger.debug(
                        f"No active split rules found for payment_type_id '{payment_type_id}'"
                    )

                if not account_allocations:
                    default_allocations = await account_manager.get_default_allocations_for_payment_type(
                        payment_type_id=payment_type_id
                    )
            else:
                logger.debug("No payment_type_id provided, skipping split code lookup")

            paystack_response = await self.paystack.initialize_transaction(
                email=email,
                amount=amount,
                reference=reference,
                callback_url=resolved_callback_url,
                split_code=split_code,
                plan=plan_code,
            )

            await self.update_data(
                "payments",
                payment_id,
                {
                    "status": "processing",
                    "authorization_url": paystack_response[
                        "authorization_url"
                    ],
                    "access_code": paystack_response["access_code"],
                    "gateway_transaction_id": paystack_response["reference"],
                },
            )

            response = {
                "payment_id": payment_id,
                "payment_reference": reference,
                "authorization_url": paystack_response["authorization_url"],
                "access_code": paystack_response["access_code"],
                "amount": amount,
                "currency": currency,
                "status": "processing",
                "split_code": split_code,  # Include split code if available
            }

            # Handle account allocations
            if account_allocations:
                await account_manager.allocate_payment_to_accounts(
                    payment_id, account_allocations
                )
            elif payment_type_id:
                if default_allocations:
                    await account_manager.allocate_payment_to_accounts(
                        payment_id, default_allocations
                    )

        payment_detail = await self.get_data(
            "payments", filters={"id": payment_id}
        )
        logger.debug(f"Payment detail: {payment_detail}")
        if payment_detail and payment_detail.get("data"):
            response["payment"] = payment_detail["data"][0]

        return await self.enrich_references(response)

    async def verify_payment(
        self,
        reference: str,
        provider: str = "paystack",
        receipt_data: Optional[str] = None,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Verify payment and update database.
        """
        reference = self._normalize_scanned_payment_reference(reference)
        provider = (provider or "paystack").strip().lower()
        payment_result = await self.get_data(
            "payments", filters={"reference": reference}
        )
        if not payment_result or not payment_result.get("data"):
            raise Error("Payment not found", 404)

        payment_data = payment_result["data"][0]
        payment_id = payment_data["id"]

        if provider == "manual" or bool(payment_data.get("is_manual")):
            if not is_payment_successful(payment_data.get("status")):
                raise Error("Manual payment is not completed", 400)
            return {
                **payment_data,
                "status": payment_status_for_wire(payment_data.get("status")),
            }

        if provider == "apple_iap":
            if not receipt_data:
                raise Error("receipt_data is required for apple_iap verification", 400)
            return await self.verify_apple_iap_payment(
                payment_id=payment_id,
                receipt_data=receipt_data,
            )

        current_status = str(payment_data.get("status") or "").strip().lower()
        if current_status in PAYMENT_HELD_STATUSES:
            # Already flagged for refund / refunded / reversed: a later
            # gateway "success" must not resurrect it or re-run bookings.
            enriched = await self.enrich_references(dict(payment_data))
            enriched["status"] = current_status
            return enriched
        if is_payment_successful(current_status):
            # Already settled (webhook or an earlier verify ran the
            # pipeline): never re-run the related-record updates.
            enriched = await self.enrich_references(dict(payment_data))
            enriched["status"] = payment_status_for_wire(current_status)
            return enriched

        verification_result = await self.paystack.verify_transaction(reference)
        gateway_status = str(verification_result.get("status") or "").strip().lower()
        stored_status = normalize_payment_status(gateway_status)

        update_data = {
            "status": stored_status,
            "gateway_response": verification_result["gateway_response"],
            "paid_at": verification_result.get("paid_at"),
        }

        # Generate QR code if payment is successful
        qr_code = None
        if is_payment_successful(stored_status):
            try:
                qr_code = await self._generate_qr_code_for_payment(
                    {**payment_data, "id": payment_id, "reference": reference},
                    fallback_payment_type="general",
                )
                if qr_code:
                    update_data["qr_code"] = qr_code
                    logger.info(
                        f"Generated QR code for payment {payment_id} via verify: {len(qr_code)} chars"
                    )
            except Exception as e:
                logger.error(f"Failed to generate QR code for payment {payment_id}: {e}", exc_info=True)

        # Same discipline as the webhook: lock the payment row, re-check its
        # status under the lock (a webhook/refund may have moved it while we
        # were at the gateway), and run the pipeline in one transaction with
        # notifications sent only after commit.
        async with send_after_commit(), self.db.transaction():
            locked_rows = await self.db.select(
                "SELECT * FROM payments WHERE id = $1 FOR UPDATE",
                (payment_id,),
            )
            locked_status = (
                str(locked_rows[0].get("status") or "").strip().lower()
                if locked_rows
                else current_status
            )
            if locked_status in PAYMENT_HELD_STATUSES or is_payment_successful(
                locked_status
            ):
                # Settled or held meanwhile: never overwrite it (e.g.
                # 'refunded' back to 'completed') or re-run the pipeline.
                held = dict(locked_rows[0]) if locked_rows else dict(payment_data)
                enriched = await self.enrich_references(held)
                enriched["status"] = (
                    locked_status
                    if locked_status in PAYMENT_HELD_STATUSES
                    else payment_status_for_wire(locked_status)
                )
                return enriched

            await self.update_data("payments", payment_id, update_data)

            # Re-fetch payment data for _update_related_records_after_payment
            updated_payment_result = await self.get_data(
                "payments", filters={"id": payment_id}
            )
            updated_payment_data = payment_data.copy()
            if updated_payment_result and updated_payment_result.get("data"):
                updated_payment_data.update(updated_payment_result["data"][0])

            await self._update_related_records_after_payment(
                payment_id, stored_status, qr_code, updated_payment_data
            )

            if is_payment_successful(stored_status):
                await self._sync_payment_allocations_from_paystack(
                    payment_id, verification_result.get("gateway_response", {})
                )

        # Re-fetch payment to get latest data including QR code
        updated_payment_result = await self.get_data(
            "payments", filters={"id": payment_id}
        )
        if updated_payment_result and updated_payment_result.get("data"):
            updated_payment_data = updated_payment_result["data"][0]
        else:
            # Fallback to original data if re-fetch fails
            updated_payment_data = {
                **payment_data,
                "status": stored_status,
                "gateway_response": verification_result["gateway_response"],
                "paid_at": verification_result.get("paid_at"),
                "qr_code": qr_code,
            }

        response = {
            "status": payment_status_for_wire(updated_payment_data.pop("status")),
            **updated_payment_data,
            "verification_result": verification_result,
        }

        await self._push_dashboard_refresh(["payments", "overview", "revenue"])

        return await self.enrich_references(response)

    async def process_webhook(
        self, event_type: str, data: Dict[str, Any]
    ) -> bool:
        """
        Process Paystack webhook events
        """
        reference = data.get("reference")
        if not reference:
            logger.error("Webhook missing reference")
            return False

        # Notifications/dashboard pushes raised by the pipeline go out only
        # after this transaction commits.
        async with send_after_commit(), self.db.transaction():
            # Prevent duplicate concurrent processing across workers/containers.
            await self.db.select(
                "SELECT pg_advisory_xact_lock(hashtext($1))",
                (f"paystack_webhook:{reference}:{event_type}",),
            )

            payment_rows = await self.db.select(
                "SELECT * FROM payments WHERE reference = $1 FOR UPDATE",
                (reference,),
            )
            if not payment_rows:
                if event_type == "charge.success" and _recurring_charge_keys(data):
                    # A Paystack subscription charge we never initialised
                    # (recurring billing is off, but a legacy subscription
                    # may still fire before it is disabled).
                    return await self._apply_recurring_membership_charge(
                        reference, event_type, data
                    )
                logger.error(f"Payment not found for reference: {reference}")
                return False
            payment_data = dict(payment_rows[0])
            payment_id = payment_data["id"]

            existing_event = await self.db.select(
                """
                SELECT id, processed
                FROM payment_webhooks
                WHERE reference = $1 AND event_type = $2
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (reference, event_type),
            )
            if existing_event and bool(existing_event[0].get("processed")):
                logger.info(
                    "Skipping already-processed webhook reference=%s event_type=%s",
                    reference,
                    event_type,
                )
                return True

            gateway = await self.get_data(
                "payment_gateways", filters={"id": payment_data["gateway_id"]}
            )
            gateway_id = (
                gateway["data"][0]["id"]
                if gateway and gateway.get("data")
                else payment_data["gateway_id"]
            )

            webhook_id = None
            if existing_event:
                webhook_id = existing_event[0].get("id")
            else:
                webhook_rows = await self.db.select(
                    """
                    INSERT INTO payment_webhooks (payment_id, gateway_id, reference, event_type, processed)
                    VALUES ($1, $2, $3, $4, false)
                    RETURNING id
                    """,
                    (payment_id, gateway_id, reference, event_type),
                )
                webhook_id = webhook_rows[0]["id"] if webhook_rows else None

            current_status = str(payment_data.get("status") or "").strip().lower()

            if event_type == "charge.success" and current_status in PAYMENT_HELD_STATUSES:
                logger.warning(
                    "Ignoring charge.success for payment %s already in %s",
                    payment_id,
                    current_status,
                )
                if webhook_id:
                    await self.update_data(
                        "payment_webhooks", webhook_id, {"processed": True}
                    )
                return True

            if event_type == "charge.success":
                # Generate QR code before updating payment
                qr_code = None
                try:
                    qr_code = await self._generate_qr_code_for_payment(
                        {**payment_data, "id": payment_id, "reference": reference},
                        fallback_payment_type="general",
                    )
                    logger.info(
                        "Generated QR code for payment %s: %s chars",
                        payment_id,
                        len(qr_code) if qr_code else 0,
                    )
                except Exception as e:
                    logger.error(f"Failed to generate QR code for payment {payment_id}: {e}", exc_info=True)

                update_data = {
                        "status": PAYMENT_STATUS_SUCCESS,
                        "gateway_response": data,
                        "paid_at": data.get("paid_at"),
                }

                if qr_code:
                    update_data["qr_code"] = qr_code
                    logger.info(f"Adding QR code to update_data for payment {payment_id}")
                else:
                    logger.warning(f"QR code is None for payment {payment_id}, will not be updated")

                logger.info(f"Updating payment {payment_id} with status=completed, qr_code={'present' if qr_code else 'missing'}")
                await self.update_data(
                    "payments",
                    payment_id,
                    update_data,
                )
                logger.info(f"Payment {payment_id} updated successfully")

                # Re-fetch payment data for _update_related_records_after_payment
                updated_payment_result = await self.get_data(
                    "payments", filters={"id": payment_id}
                )
                updated_payment_data = payment_data.copy()
                if updated_payment_result and updated_payment_result.get("data"):
                    updated_payment_data.update(updated_payment_result["data"][0])

                await self._update_related_records_after_payment(
                    payment_id, PAYMENT_STATUS_SUCCESS, qr_code, updated_payment_data
                )

                await self._sync_payment_allocations_from_paystack(
                    payment_id, data
                )

                # Webhook is the reliable server-side confirmation path for a
                # wallet top-up (the app's own /verify/ call handles the
                # common case, this covers it if the app never gets to call
                # verify — killed mid-flow, etc.). Idempotent.
                webhook_metadata = payment_data.get("metadata") or {}
                if isinstance(webhook_metadata, str):
                    try:
                        webhook_metadata = json.loads(webhook_metadata)
                    except Exception:
                        webhook_metadata = {}
                if webhook_metadata.get("purpose") == "wallet_topup":
                    try:
                        await self.confirm_wallet_topup(payment_id)
                    except Exception as e:
                        logger.error(f"Wallet top-up credit failed for payment {payment_id}: {e}", exc_info=True)

                if webhook_id:
                    await self.update_data(
                        "payment_webhooks",
                        webhook_id,
                        {"processed": True},
                    )

                await self._push_dashboard_refresh(
                    ["payments", "overview", "revenue"]
                )
                return True

            elif event_type == "charge.failed":
                if is_payment_successful(current_status) or current_status in PAYMENT_HELD_STATUSES:
                    # A stray failure event never downgrades a settled
                    # payment (or the booking it confirmed).
                    logger.warning(
                        "Ignoring charge.failed for payment %s already %s",
                        payment_id,
                        current_status,
                    )
                else:
                    await self.update_data(
                        "payments",
                        payment_id,
                        {"status": "failed", "gateway_response": data},
                    )
                    await self._update_related_records_after_payment(
                        payment_id, "failed", None, payment_data
                    )
                if webhook_id:
                    await self.update_data(
                        "payment_webhooks",
                        webhook_id,
                        {"processed": True},
                    )
                await self._push_dashboard_refresh(
                    ["payments", "overview", "revenue"]
                )
                return True

        return False

    async def _find_recurring_charge_membership(
        self, keys: Dict[str, Optional[str]]
    ) -> Optional[Dict[str, Any]]:
        """The membership a Paystack subscription charge belongs to: by
        subscription code, else by the customer's email + plan code among
        members who had a Paystack subscription."""
        if keys.get("subscription_code"):
            rows = await self.db.select(
                """
                SELECT id, account_id, membership_plan_id, paystack_subscription_code
                FROM account_memberships
                WHERE paystack_subscription_code = $1
                ORDER BY end_date DESC, created_at DESC
                LIMIT 1
                """,
                (keys["subscription_code"],),
            )
            if rows:
                return dict(rows[0])
        if keys.get("plan_code") and keys.get("email"):
            rows = await self.db.select(
                """
                SELECT am.id, am.account_id, am.membership_plan_id,
                       am.paystack_subscription_code
                FROM account_memberships am
                JOIN accounts a ON a.id = am.account_id
                JOIN membership_plans mp ON mp.id = am.membership_plan_id
                WHERE LOWER(a.email) = LOWER($1)
                  AND mp.paystack_plan_code = $2
                  AND am.paystack_subscription_code IS NOT NULL
                ORDER BY am.end_date DESC, am.created_at DESC
                LIMIT 1
                """,
                (keys["email"], keys["plan_code"]),
            )
            if rows:
                return dict(rows[0])
        return None

    async def _apply_recurring_membership_charge(
        self, reference: str, event_type: str, data: Dict[str, Any]
    ) -> bool:
        """A Paystack recurring (subscription) charge arrived for a reference
        we never created. Recurring billing is off, so it is treated as a
        one-off payment: recorded, then applied as the member's next-year
        renewal when renewal is open (from 1 November) and next year isn't
        covered yet; otherwise refunded to their wallet and staff told. The
        subscription that fired is disabled. Runs inside process_webhook's
        transaction and reference lock; re-deliveries find the payment row
        and take the normal (idempotent) path."""
        from src.modules.membership.active import club_today
        from src.modules.membership.period import (
            calendar_period,
            get_active_rows,
            insert_active_membership_row,
            lock_account_memberships,
            overlapping_active_rows,
            renewal_window_open,
        )

        keys = _recurring_charge_keys(data)
        membership = await self._find_recurring_charge_membership(keys)
        try:
            amount = (Decimal(str(data.get("amount") or 0)) / 100).quantize(Decimal("0.01"))
        except Exception:
            amount = Decimal("0.00")
        if not membership:
            logger.error(
                "Unmatched Paystack recurring charge reference=%s keys=%s", reference, keys
            )
            await self._notify_staff(
                notification_type="recurring_charge_unmatched",
                title="Unmatched Paystack recurring charge",
                message=(
                    f"A Paystack subscription charge of ₦{float(amount):,.2f} (reference "
                    f"{reference}) could not be matched to a member. Please review and refund it."
                ),
                data={"reference": reference, **{k: v for k, v in keys.items() if v}},
                idempotency_key=f"recurring_charge_unmatched:{reference}",
            )
            return False

        account_id = str(membership["account_id"])
        plan_id = str(membership["membership_plan_id"])
        sub_code = keys.get("subscription_code") or membership.get("paystack_subscription_code")
        gateway = await self.db.select(
            "SELECT id FROM payment_gateways WHERE LOWER(name) = 'paystack' LIMIT 1", ()
        )
        payment_type = await self.db.select(
            "SELECT id FROM payment_types WHERE code = 'membership' LIMIT 1", ()
        )
        if not gateway:
            logger.error("Paystack gateway row missing; cannot record recurring charge %s", reference)
            return False

        today = club_today()
        next_year = today.year + 1
        start, end = calendar_period(next_year)
        apply_renewal = False
        if renewal_window_open(today):
            await lock_account_memberships(self.db, account_id)
            rows = await get_active_rows(self.db, account_id, today)
            apply_renewal = not overlapping_active_rows(rows, start, end)
        metadata = {
            "account_id": account_id,
            "membership_plan_id": plan_id,
            "subscription_type": "membership",
            "source": "paystack_recurring_charge",
            "subscription_code": sub_code,
            "email": keys.get("email"),
        }
        if apply_renewal:
            metadata["coverage_year"] = next_year
        inserted = await self.db.select(
            """
            INSERT INTO payments (
                reference, gateway_id, amount, currency, status, method,
                payment_type_id, gateway_response, paid_at, metadata
            )
            VALUES ($1, $2, $3, $4, $5, 'card', $6, $7, $8, $9)
            ON CONFLICT (reference) DO NOTHING
            RETURNING id
            """,
            (
                reference,
                gateway[0]["id"],
                amount,
                str(data.get("currency") or "NGN"),
                PAYMENT_STATUS_SUCCESS,
                payment_type[0]["id"] if payment_type else None,
                data,
                _parse_gateway_datetime(data.get("paid_at") or data.get("paidAt")),
                metadata,
            ),
        )
        if not inserted:
            return True  # recorded by an earlier delivery
        payment_id = str(inserted[0]["id"])
        await self.db.select(
            """
            INSERT INTO payment_webhooks (payment_id, gateway_id, reference, event_type, processed)
            VALUES ($1, $2, $3, $4, true)
            RETURNING id
            """,
            (payment_id, gateway[0]["id"], reference, event_type),
        )

        # Stop this subscription for good, whatever happens to the money.
        await self.db.select(
            """
            UPDATE account_memberships
            SET auto_renewal = false, renewal_date = NULL, updated_at = CURRENT_TIMESTAMP
            WHERE account_id = $1 AND auto_renewal = true
            RETURNING id
            """,
            (account_id,),
        )
        if sub_code:
            await run_after_commit(_disable_paystack_subscription_quietly, sub_code)

        new_id = None
        if apply_renewal:
            async with self._atomic():
                new_id = await insert_active_membership_row(
                    self.db,
                    account_id=account_id,
                    membership_plan_id=plan_id,
                    start=start,
                    end=end,
                    auto_renewal=False,
                    payment_id=payment_id,
                )
        if new_id:
            from src.services.notification import NotificationService

            await run_after_commit(
                NotificationService().publish_user_notification,
                user_id=account_id,
                notification_type="membership_activated",
                title="Annual subscription paid",
                message=f"Your {next_year} annual subscription is paid. You're a member until 31 December {next_year}.",
                data={
                    "membership_id": new_id,
                    "membership_status": "Upcoming",
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                    "payment_reference": reference,
                },
                action_url="/player/membership",
                send_email=True,
                idempotency_key=f"membership_activated:{new_id}:{payment_id}",
            )
            await self._notify_staff(
                notification_type="recurring_charge_applied",
                title="Recurring membership charge applied",
                message=(
                    f"A Paystack subscription charge of ₦{float(amount):,.2f} was applied as "
                    f"a {next_year} membership renewal (reference {reference}). The "
                    "subscription has been disabled."
                ),
                data={"payment_id": payment_id, "account_id": account_id,
                      "membership_id": new_id, "year": next_year},
                idempotency_key=f"recurring_charge_applied:{payment_id}",
            )
            await self._push_dashboard_refresh(["memberships", "payments", "overview", "revenue"])
            return True

        # Renewal not open, or next year already covered: refund it.
        reason = (
            "Paystack recurring charge after recurring billing was turned off "
            + ("(next year already covered)" if renewal_window_open(today)
               else "(renewal not open yet)")
        )
        refund = None
        try:
            refund = await self.refund_payment_to_wallet(
                payment_id, account_id, reason=reason,
                context={"refund_trigger": "recurring_charge_after_billing_off"},
            )
        except Exception as exc:
            logger.error(f"Wallet refund of recurring charge {payment_id} failed: {exc}")
        refunded = float((refund or {}).get("refund_amount") or 0)
        if refund:
            from src.services.notification import NotificationService

            await run_after_commit(
                NotificationService().publish_user_notification,
                user_id=account_id,
                notification_type="membership_payment_refunded",
                title="Automatic charge refunded",
                message=(
                    f"Your card was charged ₦{refunded:,.2f} by an old automatic membership "
                    "renewal. Automatic renewals have been turned off, so the full amount has "
                    "been refunded to your TYB wallet. Renew in the app from 1 November."
                ),
                data={"payment_id": payment_id, "refund_amount": refunded,
                      "refund_method": "wallet",
                      "wallet_balance": refund.get("wallet_balance")},
                action_url="/player/membership",
                send_email=True,
                idempotency_key=f"membership_payment_refunded:{payment_id}",
            )
        await self._notify_staff(
            notification_type="recurring_charge_refunded" if refund else "recurring_charge_refund_failed",
            title=(
                "Recurring membership charge refunded" if refund
                else "Recurring membership charge needs a refund"
            ),
            message=(
                f"A Paystack subscription charge of ₦{float(amount):,.2f} (reference {reference}) "
                + (f"was refunded to the member's wallet: {reason}."
                   if refund else f"could not be refunded automatically: {reason}.")
            ),
            data={"payment_id": payment_id, "account_id": account_id, "reference": reference},
            idempotency_key=f"recurring_charge_refund:{payment_id}",
        )
        await self._push_dashboard_refresh(["payments", "overview", "revenue"])
        return True

    async def get_payment_status(self, payment_id: str) -> Dict[str, Any]:
        """
        Get payment status and details by payment ID
        """
        payment = await self.get_data("payments", filters={"id": payment_id})
        if not payment or not payment.get("data"):
            raise Error("Payment not found", 404)

        row = dict(payment["data"][0])
        row["status"] = payment_status_for_wire(row.get("status"))
        return await self.enrich_references(row)

    async def _sync_payment_allocations_from_paystack(
        self, payment_id: str, paystack_data: Dict[str, Any]
    ) -> None:
        """
        Sync payment allocations from Paystack split data.
        This ensures our accounting records match what Paystack actually split.
        """
        try:
            # Savepoint: a failed/duplicate allocation insert must not abort
            # the caller's (webhook/verify) transaction.
            async with self._atomic():
                split_data = paystack_data.get("split") or {}
                if not split_data:
                    return  # No split used

                payment = await self.get_data(
                    "payments", filters={"id": payment_id}, enrich=False
                )
                if not payment:
                    return

                payment_amount = float(payment.get("amount", 0))
                payment_type_id = payment.get("payment_type_id")

                if not payment_type_id:
                    return

                from src.modules.payment.manager import PaymentAccountManager

                account_manager = PaymentAccountManager(self.db)

                split_rules = await account_manager.get_split_rules(
                    payment_type_id=payment_type_id, is_active=True
                )

                if not split_rules:
                    return

                subaccounts = split_data.get("subaccounts", [])

                temp_allocations = []
                for subaccount in subaccounts:
                    subaccount_code = subaccount.get("subaccount")
                    share_percentage = float(subaccount.get("share", 0))

                    for rule in split_rules:
                        account = await account_manager.get_data(
                            "payment_accounts",
                            filters={"id": rule["payment_account_id"]},
                            enrich=False,
                        )
                        if (
                            account
                            and account.get("paystack_subaccount_code")
                            == subaccount_code
                        ):
                            allocation_amount = (
                                payment_amount * share_percentage
                            ) / 100.0
                            temp_allocations.append(
                                {
                                    "payment_account_id": account["id"],
                                    "allocation_percentage": share_percentage,
                                    "allocation_amount": allocation_amount,  # Don't round yet
                                    "is_primary": rule.get("is_primary", False),
                                }
                            )
                            break

                allocations = []
                total_allocated = 0.0
                for i, temp_alloc in enumerate(temp_allocations):
                    if i < len(temp_allocations) - 1:
                        rounded_amount = round(temp_alloc["allocation_amount"], 2)
                    else:
                        rounded_amount = round(payment_amount - total_allocated, 2)
                
                    allocations.append(
                        {
                            "payment_account_id": temp_alloc["payment_account_id"],
                            "allocation_percentage": temp_alloc["allocation_percentage"],
                            "allocation_amount": rounded_amount,
                            "is_primary": temp_alloc["is_primary"],
                        }
                    )
                    total_allocated += rounded_amount

                if allocations:
                    existing = await account_manager.get_payment_allocations(
                        payment_id
                    )
                    if not existing:
                        await account_manager.allocate_payment_to_accounts(
                            payment_id, allocations
                        )
                        logger.info(
                            f"Synced payment {payment_id} allocations from Paystack split"
                        )
        except Exception as e:
            logger.error(
                f"Failed to sync payment allocations from Paystack for payment {payment_id}: {e}"
            )

    async def get_payment_status_by_reference(
        self, reference: str
    ) -> Dict[str, Any]:
        """
        Get payment status and details by payment reference
        """
        payment = await self.get_data(
            "payments", filters={"reference": reference}
        )
        if not payment or not payment.get("data"):
            raise Error("Payment not found", 404)

        row = dict(payment["data"][0])
        row["status"] = payment_status_for_wire(row.get("status"))
        return await self.enrich_references(row)

    async def refund_payment(
        self,
        payment_id: str,
        amount: Optional[float] = None,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process payment refund (placeholder for future implementation)
        """
        payment = await self.get_data("payments", filters={"id": payment_id})
        if not payment or not payment.get("data"):
            raise Error("Payment not found", 404)

        payment_data = payment["data"][0]

        if not is_payment_successful(payment_data.get("status")):
            raise Error("Only completed payments can be refunded", 400)

        # TODO: Implement actual refund logic with Paystack
        # For now, just update the payment status
        refund_amount = amount if amount is not None else float(payment_data["amount"])

        existing_metadata = payment_data.get("metadata") or {}
        if isinstance(existing_metadata, str):
            try:
                existing_metadata = json.loads(existing_metadata)
            except (ValueError, TypeError):
                existing_metadata = {}

        await self.update_data(
            "payments",
            payment_id,
            {
                "status": "refunded",
                "metadata": {
                    **existing_metadata,
                    "refund_amount": refund_amount,
                    "refund_reason": reason,
                    "refunded_at": datetime.utcnow().isoformat(),
                },
            },
        )

        response = {
            "payment_id": payment_id,
            "refund_amount": refund_amount,
            "status": "refunded",
        }

        await self._push_dashboard_refresh(["payments", "overview", "revenue"])

        return await self.enrich_references(response)

    async def _notify_staff(
        self,
        notification_type: str,
        title: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
    ) -> int:
        """In-app notification to every active admin/staff account. Never
        raises -- a notification problem must not undo a money movement.
        Inside a webhook/verify transaction it is sent after commit (returns
        0 then)."""
        return await run_after_commit(
            self._notify_staff_now,
            notification_type=notification_type,
            title=title,
            message=message,
            data=data,
            idempotency_key=idempotency_key,
        ) or 0

    async def _notify_staff_now(
        self,
        notification_type: str,
        title: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
    ) -> int:
        try:
            rows = await self.db.select(
                """
                SELECT id FROM accounts
                WHERE account_type IN ('admin', 'staff')
                  AND COALESCE(is_active, true) = true
                """,
                (),
            )
        except Exception as exc:
            logger.error(f"Failed to load staff accounts for {notification_type}: {exc}")
            return 0

        from src.services.notification import NotificationService

        service = NotificationService()
        sent = 0
        for row in rows or []:
            staff_id = str(row.get("id"))
            try:
                await service.publish_user_notification(
                    user_id=staff_id,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    data=data or {},
                    is_action_required=True,
                    send_email=False,
                    idempotency_key=(
                        f"{idempotency_key}:{staff_id}" if idempotency_key else None
                    ),
                )
                sent += 1
            except Exception as exc:
                logger.error(
                    f"Failed to notify staff {staff_id} ({notification_type}): {exc}"
                )
        return sent

    async def _merge_payment_metadata(
        self, payment_id: str, patch: Dict[str, Any], status: Optional[str] = None
    ) -> None:
        # The DB layer JSON-encodes jsonb parameters itself, so pass a plain
        # (JSON-safe) dict -- a pre-serialised string would be stored as a
        # JSON string and `||` would turn metadata into an array. Rows saved
        # as strings by older code are unwrapped before merging.
        if status:
            await self.db.commit(
                """
                UPDATE payments
                SET status = $3,
                    metadata = (CASE jsonb_typeof(metadata)
                    WHEN 'object' THEN metadata
                    WHEN 'string' THEN COALESCE((metadata #>> '{}')::jsonb, '{}'::jsonb)
                    ELSE '{}'::jsonb END) || $2::jsonb,
                    updated_at = NOW()
                WHERE id = $1
                """,
                (payment_id, json.loads(json.dumps(patch, default=str)), status),
            )
        else:
            await self.db.commit(
                """
                UPDATE payments
                SET metadata = (CASE jsonb_typeof(metadata)
                    WHEN 'object' THEN metadata
                    WHEN 'string' THEN COALESCE((metadata #>> '{}')::jsonb, '{}'::jsonb)
                    ELSE '{}'::jsonb END) || $2::jsonb,
                    updated_at = NOW()
                WHERE id = $1
                """,
                (payment_id, json.loads(json.dumps(patch, default=str))),
            )

    async def flag_payment_for_refund(
        self,
        payment_id: str,
        reason: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        The payer's money arrived but what it paid for can no longer be
        honoured (e.g. the booking expired and the seats were taken). Mark the
        payment refund_pending (excluded from revenue, never re-confirmed by a
        later verify/webhook) and alert staff to refund it manually.
        """
        if not payment_id:
            return
        context = dict(context or {})
        await self._merge_payment_metadata(
            str(payment_id),
            {
                "refund_required": True,
                "refund_reason": reason,
                "refund_flagged_at": datetime.utcnow().isoformat(),
                **context,
            },
            status=PAYMENT_STATUS_REFUND_PENDING,
        )
        await self._notify_staff(
            notification_type="payment_refund_required",
            title="Payment needs a refund",
            message=f"{reason}. Payment {payment_id} has been marked refund_pending.",
            data={"payment_id": str(payment_id), "reason": reason, **context},
            idempotency_key=f"payment_refund_required:{payment_id}",
        )

    async def flag_payment_for_review(
        self,
        payment_id: str,
        reason: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Flag a payment (and what it paid for) for staff review without
        changing the booking/membership it settled."""
        if not payment_id:
            return
        context = dict(context or {})
        try:
            await self._merge_payment_metadata(
                str(payment_id),
                {
                    "staff_review_required": True,
                    "staff_review_reason": reason,
                    "staff_review_flagged_at": datetime.utcnow().isoformat(),
                    **context,
                },
            )
        except Exception as exc:
            logger.error(f"Failed to flag payment {payment_id} for review: {exc}")
        await self._notify_staff(
            notification_type="payment_review_required",
            title="Payment needs review",
            message=f"{reason}. Payment {payment_id}.",
            data={"payment_id": str(payment_id), "reason": reason, **context},
            idempotency_key=f"payment_review_required:{payment_id}",
        )

    async def refund_duplicate_membership_payment(
        self,
        membership: Dict[str, Any],
        payment_id: str,
        year: int,
    ) -> Optional[Dict[str, Any]]:
        """A confirmed membership payment for a year the person is already
        covered for (double checkout): cancel the duplicate pending row,
        refund the full amount to the payer's wallet, and tell the payer and
        staff. Idempotent (the wallet refund and the notifications are)."""
        membership_id = str(membership.get("id"))
        # The member paid for their own membership (payments has no payer
        # column; the checkout records account_id in metadata).
        payer_id = None
        try:
            rows = await self.db.select(
                "SELECT metadata->>'account_id' AS account_id FROM payments WHERE id = $1",
                (str(payment_id),),
            )
            if rows and rows[0].get("account_id"):
                payer_id = str(rows[0]["account_id"])
        except Exception as exc:
            logger.error(f"Failed to load payer of payment {payment_id}: {exc}")
        payer_id = payer_id or (
            str(membership["account_id"]) if membership.get("account_id") else None
        )

        try:
            await self.db.select(
                """
                UPDATE account_memberships
                SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
                WHERE id = $1 AND LOWER(COALESCE(status, '')) <> 'active'
                RETURNING id
                """,
                (membership_id,),
            )
        except Exception as exc:
            logger.error(f"Failed to cancel duplicate membership {membership_id}: {exc}")

        reason = f"Duplicate membership payment: {year} is already covered"
        refund: Optional[Dict[str, Any]] = None
        try:
            refund = await self.refund_payment_to_wallet(
                str(payment_id),
                payer_id,
                reason=reason,
                context={
                    "membership_id": membership_id,
                    "refund_trigger": "duplicate_membership_payment",
                    "covered_year": year,
                },
            )
        except Exception as exc:
            logger.error(
                f"Wallet refund of duplicate membership payment {payment_id} failed: {exc}"
            )
            await self._notify_staff(
                notification_type="membership_duplicate_refund_failed",
                title="Duplicate membership payment needs a refund",
                message=(
                    f"A membership payment for {year} arrived for someone already covered "
                    f"for that year, and the automatic wallet refund failed: {exc}. "
                    f"Payment {payment_id}."
                ),
                data={"payment_id": str(payment_id), "membership_id": membership_id,
                      "account_id": payer_id, "year": year},
                idempotency_key=f"membership_duplicate_refund_failed:{payment_id}",
            )
            return None

        amount = float(refund.get("refund_amount") or 0)
        if payer_id:
            try:
                from src.services.notification import NotificationService

                await run_after_commit(
                    NotificationService().publish_user_notification,
                    user_id=payer_id,
                    notification_type="membership_payment_refunded",
                    title="Duplicate membership payment refunded",
                    message=(
                        f"You already have an active membership for {year}, so your extra "
                        f"payment of ₦{amount:,.2f} has been refunded to your wallet."
                    ),
                    data={
                        "payment_id": str(payment_id),
                        "membership_id": membership_id,
                        "refund_amount": amount,
                        "refund_method": "wallet",
                        "year": year,
                        "wallet_balance": refund.get("wallet_balance"),
                    },
                    send_email=True,
                    idempotency_key=f"membership_payment_refunded:{payment_id}",
                )
            except Exception as exc:
                logger.error(f"Failed to notify payer about duplicate refund {payment_id}: {exc}")
        await self._notify_staff(
            notification_type="membership_duplicate_payment_refunded",
            title="Duplicate membership payment refunded",
            message=(
                f"A second membership payment for {year} was refunded to the payer's "
                f"wallet (₦{amount:,.2f}). Payment {payment_id}."
            ),
            data={"payment_id": str(payment_id), "membership_id": membership_id,
                  "account_id": payer_id, "year": year, "refund_amount": amount},
            idempotency_key=f"membership_duplicate_payment_refunded:{payment_id}",
        )
        return refund

    async def refund_payment_to_wallet(
        self,
        payment_id: str,
        account_id: str,
        amount: Optional[Any] = None,
        reason: str = "Refund",
        context: Optional[Dict[str, Any]] = None,
        refunded_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Instantly refund a settled (or refund_pending) payment into the
        golfer's wallet: credit the wallet with a 'refund' transaction linked
        to the payment, and mark the payment refunded (or partially_refunded
        when `amount` is less than what was paid).

        Idempotent and race-safe: runs under a row lock on the payment, and a
        payment that already has a wallet refund transaction is never
        credited twice (even if a racing verify/webhook rewrote its status
        back to completed in between) -- the existing refund is returned with
        `already_refunded: True`.
        """
        if not payment_id:
            raise Error("No payment to refund", 400)
        if not account_id:
            raise Error("No account to refund to", 400)
        context = dict(context or {})

        # A SAVEPOINT when called inside a caller's transaction (webhook,
        # booking cancel): a failure here -- including a unique violation on
        # the one-refund-per-payment index from a racing refund -- rolls back
        # only this refund, never the caller's whole transaction.
        try:
            async with self._atomic():
                rows = await self.db.select(
                    "SELECT id, amount, status, metadata FROM payments WHERE id = $1 FOR UPDATE",
                    (str(payment_id),),
                )
                if not rows:
                    raise Error("Payment not found", 404)
                payment_row = dict(rows[0])
                current_status = str(payment_row.get("status") or "").strip().lower()

                existing = await self.db.select(
                    """
                    SELECT * FROM wallet_transactions
                    WHERE payment_id = $1 AND type = 'refund'
                    ORDER BY created_at ASC
                    LIMIT 1
                    """,
                    (str(payment_id),),
                )
                if existing:
                    tx = dict(existing[0])
                    if current_status not in {"refunded", "partially_refunded"}:
                        await self._merge_payment_metadata(
                            str(payment_id), {"refund_reasserted_at": datetime.utcnow().isoformat()},
                            status="refunded",
                        )
                    return {
                        "payment_id": str(payment_id),
                        "refund_amount": float(tx.get("amount") or 0),
                        "status": "refunded",
                        "wallet_transaction": tx,
                        "wallet_balance": float(tx.get("balance_after") or 0),
                        "already_refunded": True,
                    }

                if not (
                    is_payment_successful(current_status)
                    or current_status == PAYMENT_STATUS_REFUND_PENDING
                ):
                    raise Error(
                        f"Only a settled payment can be refunded (status: {current_status or 'unknown'})",
                        400,
                    )

                paid = Decimal(str(payment_row.get("amount") or 0))
                refund_amount = (
                    Decimal(str(amount)).quantize(Decimal("0.01"))
                    if amount is not None
                    else paid
                )
                if refund_amount <= 0:
                    raise Error("Refund amount must be positive", 400)
                if paid > 0 and refund_amount > paid:
                    raise Error("Refund amount cannot exceed the amount paid", 400)

                credit = await self.credit_wallet(
                    str(account_id),
                    float(refund_amount),
                    payment_id=str(payment_id),
                    notes=f"Refund: {reason}",
                    transaction_type="refund",
                )
                new_status = (
                    "partially_refunded" if paid > 0 and refund_amount < paid else "refunded"
                )
                await self._merge_payment_metadata(
                    str(payment_id),
                    {
                        "refund_amount": float(refund_amount),
                        "refund_reason": reason,
                        "refund_method": "wallet",
                        "refunded_at": datetime.utcnow().isoformat(),
                        "refunded_by": str(refunded_by) if refunded_by else None,
                        "wallet_transaction_id": str(credit["transaction"].get("id")),
                        "refund_required": False,
                        **context,
                    },
                    status=new_status,
                )
        except Exception as exc:
            if not _is_unique_violation(exc):
                raise
            existing = await self.db.select(
                """
                SELECT * FROM wallet_transactions
                WHERE payment_id = $1 AND type = 'refund'
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (str(payment_id),),
            )
            if not existing:
                raise
            tx = dict(existing[0])
            logger.info(f"Wallet refund for payment {payment_id} already credited (unique index)")
            return {
                "payment_id": str(payment_id),
                "refund_amount": float(tx.get("amount") or 0),
                "status": "refunded",
                "wallet_transaction": tx,
                "wallet_balance": float(tx.get("balance_after") or 0),
                "already_refunded": True,
            }

        try:
            await self._push_dashboard_refresh(["payments", "overview", "revenue"])
        except Exception as exc:
            logger.error(f"Dashboard refresh after wallet refund failed: {exc}")

        return {
            "payment_id": str(payment_id),
            "refund_amount": float(refund_amount),
            "status": new_status,
            "wallet_transaction": credit["transaction"],
            "wallet_balance": credit["balance"],
            "already_refunded": False,
        }

    async def _update_related_records_after_payment(
        self, payment_id: str, status: str, qr_code: Optional[str] = None, payment_data: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Update related domain records (e.g., tee time bookings, round participants) when payment status changes.
        """

        if not payment_id or not status:
            return
        payment_data = payment_data or {}

        normalized_status = status.lower()
        success_statuses = set(PAYMENT_SUCCESS_STATUSES)
        failure_statuses = set(PAYMENT_FAILURE_STATUSES)

        # Update tee time bookings
        try:
            tee_time_bookings = await self.db.select(
                """
                SELECT id, booking_status
                FROM tee_time_bookings
                WHERE payment_id = $1
                """,
                (payment_id,),
            )
        except Exception as exc:
            logger.error(
                "Failed to fetch tee time bookings for payment_id=%s error=%s",
                payment_id,
                exc,
            )
            tee_time_bookings = []

        for booking in tee_time_bookings or []:
            booking_id = booking.get("id")
            if not booking_id:
                continue

            try:
                if normalized_status in success_statuses:
                    # pending -> confirmed only, under a row lock; a booking
                    # that expired meanwhile is re-reserved or the payment is
                    # flagged for refund (see TeeTimeService.finalize_paid_booking).
                    from src.modules.tee_time.service import TeeTimeService

                    # Savepoint: a failure confirming this booking must not
                    # abort the caller's (webhook/verify) transaction.
                    async with self._atomic():
                        finalize = await TeeTimeService(self.db).finalize_paid_booking(
                            str(booking_id), payment_id=str(payment_id), qr_code=qr_code
                        )
                    if finalize.get("outcome") not in {"confirmed", "reinstated"}:
                        continue
                    try:
                        from src.services.notification import NotificationService

                        booking_details = await self.db.select(
                            """
                            SELECT b.account_id, b.total_price, t.tee_date, t.tee_time
                            FROM tee_time_bookings b
                            LEFT JOIN tee_times t ON t.id = b.tee_time_id
                            WHERE b.id = $1
                            LIMIT 1
                            """,
                            (booking_id,),
                        )
                        detail = booking_details[0] if booking_details else {}
                        if detail.get("account_id"):
                            await run_after_commit(
                                NotificationService().publish_user_notification,
                                user_id=str(detail.get("account_id")),
                                notification_type="tee_time_payment_success",
                                title="Tee Time Booking Confirmed",
                                message="Your tee time booking payment was successful.",
                                data={
                                    "payment_amount": str(detail.get("total_price") or payment_data.get("amount") or ""),
                                    "payment_reference": payment_data.get("reference"),
                                    "payment_status": "confirmed",
                                    "payment_date": str(payment_data.get("paid_at") or payment_data.get("updated_at") or ""),
                                    "tee_date": str(detail.get("tee_date") or ""),
                                    "tee_time": str(detail.get("tee_time") or ""),
                                    "qr_code": qr_code,
                                    "booking_id": str(booking_id),
                                },
                                send_email=True,
                                idempotency_key=f"tee_time_payment_success:{booking_id}:{payment_id}",
                            )
                        await run_after_commit(TeeTimeService(self.db).notify_booking_players, str(booking_id))
                    except Exception as notify_exc:
                        logger.error(
                            "Failed to notify tee time payment success booking_id=%s payment_id=%s error=%s",
                            booking_id,
                            payment_id,
                            notify_exc,
                        )
                elif normalized_status in failure_statuses:
                    current_booking_status = str(
                        booking.get("booking_status") or ""
                    ).strip().lower()
                    if current_booking_status in CONFIRMED_BOOKING_STATUSES:
                        # Never downgrade a confirmed booking on a failure
                        # event. A reversal (money pulled back after the
                        # fact) goes to staff for review instead.
                        if normalized_status == "reversed":
                            await self.flag_payment_for_review(
                                str(payment_id),
                                reason="Payment reversed after the tee-time booking was confirmed",
                                context={"booking_id": str(booking_id)},
                            )
                        continue
                    if current_booking_status != "pending":
                        # Cancelled/expired: nothing to tell the golfer.
                        continue
                    # Pending stays pending; the expiry cleanup releases it.
                    try:
                        from src.services.notification import NotificationService

                        booking_details = await self.db.select(
                            """
                            SELECT b.account_id, b.total_price, t.tee_date, t.tee_time
                            FROM tee_time_bookings b
                            LEFT JOIN tee_times t ON t.id = b.tee_time_id
                            WHERE b.id = $1
                            LIMIT 1
                            """,
                            (booking_id,),
                        )
                        detail = booking_details[0] if booking_details else {}
                        if detail.get("account_id"):
                            await run_after_commit(
                                NotificationService().publish_user_notification,
                                user_id=str(detail.get("account_id")),
                                notification_type="tee_time_payment_failed",
                                title="Tee Time Payment Failed",
                                message="Your tee time booking payment could not be completed.",
                                data={
                                    "payment_amount": str(detail.get("total_price") or payment_data.get("amount") or ""),
                                    "payment_reference": payment_data.get("reference"),
                                    "payment_status": "failed",
                                    "tee_date": str(detail.get("tee_date") or ""),
                                    "tee_time": str(detail.get("tee_time") or ""),
                                    "booking_id": str(booking_id),
                                },
                                send_email=True,
                                idempotency_key=f"tee_time_payment_failed:{booking_id}:{payment_id}",
                            )
                    except Exception as notify_exc:
                        logger.error(
                            "Failed to notify tee time payment failure booking_id=%s payment_id=%s error=%s",
                            booking_id,
                            payment_id,
                            notify_exc,
                        )
            except Exception as exc:
                logger.error(
                    "Failed to update tee time booking %s for payment_id=%s status=%s error=%s",
                    booking_id,
                    payment_id,
                    status,
                    exc,
                )

        # Update memberships linked to this payment
        try:
            memberships = await self.db.select(
                """
                SELECT id, status, account_id, start_date, end_date, auto_renewal,
                       membership_plan_id, payment_id
                FROM account_memberships
                WHERE payment_id = $1
                """,
                (payment_id,),
            )
        except Exception as exc:
            logger.error(
                "Failed to fetch memberships for payment_id=%s error=%s",
                payment_id,
                exc,
            )
            memberships = []

        for membership in memberships or []:
            membership_id = membership.get("id")
            if not membership_id:
                continue

            try:
                if normalized_status in success_statuses:
                    if membership.get("status") != "active":
                        # Calendar-year period fixed at activation; see
                        # src/modules/membership/period.py.
                        from src.modules.membership.period import (
                            MembershipYearAlreadyCovered,
                            activate_membership_row,
                        )

                        if str(membership.get("status") or "").strip().lower() == "cancelled":
                            # A duplicate already refunded (or a cancelled
                            # checkout): never revive it from a late event.
                            continue
                        try:
                            # Savepoint: a unique violation activating the
                            # row must not abort the caller's transaction.
                            async with self._atomic():
                                activated = await activate_membership_row(
                                    self.db, dict(membership)
                                )
                        except MembershipYearAlreadyCovered as dup:
                            await self.refund_duplicate_membership_payment(
                                dict(membership), str(payment_id), dup.year
                            )
                            continue
                        end_shown = activated.get("coverage_end_date") or activated.get("end_date")
                        if end_shown:
                            membership["end_date"] = end_shown
                        try:
                            from src.services.notification import NotificationService

                            await run_after_commit(
                                NotificationService().publish_user_notification,
                                user_id=membership.get("account_id"),
                                notification_type="membership_activated",
                                title="Membership Activated",
                                message="Your membership payment has been confirmed and your plan is now active.",
                                data={
                                    "membership_status": "Active",
                                    "end_date": str(membership.get("end_date") or ""),
                                },
                                send_email=True,
                                idempotency_key=f"membership_activated:{membership_id}:{payment_id}",
                            )
                        except Exception as notify_exc:
                            logger.error(
                                "Failed to notify membership activation membership_id=%s payment_id=%s error=%s",
                                membership_id,
                                payment_id,
                                notify_exc,
                            )
                elif normalized_status in failure_statuses:
                    current_membership_status = str(
                        membership.get("status") or ""
                    ).strip().lower()
                    if current_membership_status in {"active", "paid"}:
                        # Never downgrade an active/paid membership on a
                        # failure event (late/duplicate charge.failed etc.).
                        # A reversal of money already settled goes to staff
                        # for review instead of silently deactivating.
                        if normalized_status == "reversed":
                            await self.flag_payment_for_review(
                                str(payment_id),
                                reason="Payment reversed after the membership was activated",
                                context={"membership_id": str(membership_id)},
                            )
                        continue
                    if current_membership_status in {"pending", "new", ""}:
                        # Status unchanged; just tell the golfer to retry.
                        try:
                            from src.services.notification import NotificationService

                            await run_after_commit(
                                NotificationService().publish_user_notification,
                                user_id=membership.get("account_id"),
                                notification_type="membership_payment_pending",
                                title="Membership Payment Update",
                                message="We could not confirm your annual subscription payment. Please try again.",
                                data={},
                                send_email=True,
                                idempotency_key=f"membership_payment_pending:{membership_id}:{payment_id}",
                            )
                        except Exception as notify_exc:
                            logger.error(
                                "Failed to notify membership pending membership_id=%s payment_id=%s error=%s",
                                membership_id,
                                payment_id,
                                notify_exc,
                            )
            except Exception as exc:
                logger.error(
                    "Failed to update membership %s for payment_id=%s status=%s error=%s",
                    membership_id,
                    payment_id,
                    status,
                    exc,
                )

        # Update or create round participants for guest payments
        try:
            # Get payment metadata to check for round_id
            payment_metadata_raw = payment_data.get("metadata", {})
            payment_metadata = {}
            
            if payment_metadata_raw:
                import json
                if isinstance(payment_metadata_raw, str):
                    try:
                        payment_metadata = json.loads(payment_metadata_raw)
                    except (json.JSONDecodeError, TypeError):
                        payment_metadata = {}
                elif isinstance(payment_metadata_raw, dict):
                    payment_metadata = payment_metadata_raw
            
            round_id = payment_metadata.get("round_id")
            account_id = payment_metadata.get("account_id")
            green_fee_amount = payment_metadata.get("green_fee_amount")
            
            # Check if participant already exists by linked payment
            round_participants = await self.db.select(
                """
                SELECT id, round_id, account_id, status
                FROM round_participants
                WHERE payment_id = $1
                """,
                (payment_id,),
            )

            if (not round_participants) and round_id and account_id:
                # Fallback: locate invite row by round/account even if payment_id was not attached yet
                round_participants = await self.db.select(
                    """
                    SELECT id, round_id, account_id, status
                    FROM round_participants
                    WHERE round_id = $1 AND account_id = $2
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (round_id, account_id),
                )
            
            if round_participants and len(round_participants) > 0:
                # Update existing participant with QR code
                for participant in round_participants:
                    participant_id = participant.get("id")
                    if not participant_id:
                        continue

                    try:
                        if normalized_status in success_statuses:
                            update_payload = {
                                "payment_id": payment_id,
                                "status": "active",
                            }
                            if qr_code:
                                update_payload["qr_code"] = qr_code
                            await self.update_data(
                                "round_participants",
                                participant_id,
                                update_payload,
                            )
                    except Exception as exc:
                        logger.error(
                            "Failed to update round participant %s for payment_id=%s error=%s",
                            participant_id,
                            payment_id,
                            exc,
                        )
            elif normalized_status in success_statuses and round_id and account_id:
                # Create new participant when payment is completed
                try:
                    from src.core.manager import BaseManager
                    manager = BaseManager(self.db)
                    
                    participant_data = {
                        "round_id": round_id,
                        "account_id": account_id,
                        "is_guest": True,
                        "green_fee_amount": green_fee_amount or payment_data.get("amount"),
                        "payment_id": payment_id,
                        "status": "active",
                        "qr_code": qr_code,
                    }
                    
                    # Savepoint: a duplicate participant row must not abort
                    # the caller's (webhook/verify) transaction.
                    async with self._atomic():
                        await manager.create_data("round_participants", participant_data)
                    logger.info(f"Created round participant for guest payment {payment_id}, round_id={round_id}, account_id={account_id}")
                except Exception as exc:
                    logger.error(
                        "Failed to create round participant for payment_id=%s round_id=%s account_id=%s error=%s",
                        payment_id,
                        round_id,
                        account_id,
                        exc,
                    )

            # Send green-fee payment confirmation notification/email
            try:
                if normalized_status in success_statuses and round_id:
                    notify_account_id = account_id
                    if not notify_account_id and round_participants:
                        notify_account_id = round_participants[0].get("account_id")

                    if notify_account_id:
                        from src.services.notification import NotificationService

                        await run_after_commit(
                            NotificationService().publish_user_notification,
                            user_id=str(notify_account_id),
                            notification_type="payment_confirmed",
                            title="Payment Confirmed",
                            message="Your green fee payment has been confirmed successfully.",
                            data={
                                "payment_amount": str(green_fee_amount or payment_data.get("amount") or ""),
                                "payment_reference": payment_data.get("reference"),
                                "payment_status": "confirmed",
                                "payment_date": str(payment_data.get("paid_at") or payment_data.get("updated_at") or ""),
                                "qr_code": qr_code,
                                "round_id": str(round_id),
                            },
                            send_email=True,
                            idempotency_key=f"payment_confirmed:green_fee:{payment_id}",
                        )
            except Exception as notify_exc:
                logger.error(
                    "Failed to notify green-fee payment confirmation payment_id=%s error=%s",
                    payment_id,
                    notify_exc,
                )
        except Exception as exc:
            logger.error(
                "Failed to process round participants for payment_id=%s error=%s",
                payment_id,
                    exc,
                )

    async def create_manual_payment(
        self,
        amount: float,
        payment_type_id: str,
        currency: str = "NGN",
        method: str = "cash",
        account_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        notes: Optional[str] = None,
        account_allocations: Optional[List[Dict[str, Any]]] = None,
        created_by: Optional[str] = None,
        gateway_name: str = "manual",
    ) -> Dict[str, Any]:
        """
        Create a manual payment (for admin to record payments like donations, cash payments, etc.)
        — or, with gateway_name="wallet", a wallet-funded payment (see pay_from_wallet below).
        Either way this is the same "money already settled, just record it" path: it
        never talks to Paystack. Manual payments run through split-rule allocation;
        wallet ones don't (the top-up was split on Paystack).
        """
        if amount is None or float(amount) <= 0:
            raise Error("Invalid payment amount", 400)

        if not payment_type_id:
            raise Error("Payment type ID is required", 400)

        gateway = await self.get_data(
            "payment_gateways", filters={"name": gateway_name}
        )

        if not gateway or not gateway.get("data"):
            gateway_data = {
                "name": gateway_name,
                "description": f"{gateway_name.title()} payment gateway",
                "is_active": True,
            }
            gateway_result = await self.create_data(
                "payment_gateways", gateway_data
            )
            gateway_id = (
                gateway_result.get("id")
                if isinstance(gateway_result, dict)
                else gateway_result[0].get("id")
            )
        else:
            gateway_id = gateway["data"][0]["id"]

        reference = f"{gateway_name.upper()}_{uuid.uuid4().hex[:12].upper()}"

        payment_data = {
            "reference": reference,
            "gateway_id": gateway_id,
            "amount": Decimal(str(amount)).quantize(Decimal("0.01")),
            "currency": currency,
            "status": PAYMENT_STATUS_SUCCESS,  # Manual payments are settled on entry
            "method": method,
            "payment_type_id": payment_type_id,
            "is_manual": True,
            "paid_at": datetime.utcnow(),
            "metadata": metadata or {},
            "notes": notes,
            "created_by": created_by,
        }

        # Add account_id to metadata if provided
        if account_id:
            payment_data["metadata"] = {
                **(payment_data.get("metadata") or {}),
                "account_id": account_id,
            }

        payment_result = await self.create_data("payments", payment_data)
        payment_id = (
            payment_result.get("id")
            if isinstance(payment_result, dict)
            else payment_result[0].get("id")
        )

        # Wallet money was already split on Paystack when it was topped up;
        # allocating the spend (or an admin credit) again would count it twice.
        if gateway_name == "wallet":
            pass
        # Handle account allocations if provided
        elif account_allocations:
            from src.modules.payment.manager import PaymentAccountManager

            account_manager = PaymentAccountManager(self.db)
            await account_manager.allocate_payment_to_accounts(
                payment_id, account_allocations
            )
        else:
            # If no allocations provided and payment_type_id is specified, try to find default account
            if payment_type_id:
                from src.modules.payment.manager import PaymentAccountManager

                account_manager = PaymentAccountManager(self.db)
                default_allocations = await account_manager.get_default_allocations_for_payment_type(
                    payment_type_id=payment_type_id
                )
                if default_allocations:
                    await account_manager.allocate_payment_to_accounts(
                        payment_id, default_allocations
                    )

        await self._push_dashboard_refresh(["payments", "overview", "revenue"])

        payment_detail = await self.get_data(
            "payments", filters={"id": payment_id}
        )
        response = {
            "payment_id": payment_id,
            "payment_reference": reference,
            "amount": amount,
            "currency": currency,
            "status": PAYMENT_STATUS_SUCCESS,
            "payment_type_id": payment_type_id,
            "is_manual": True,
        }

        if payment_detail and payment_detail.get("data"):
            response["payment"] = payment_detail["data"][0]

        return await self.enrich_references(response)

    # ------------------------------------------------------------------
    # Wallet — a golfer's non-withdrawable, non-transferable store credit.
    # Top-ups go through Paystack like any other payment (see
    # initiate_wallet_topup / confirm_wallet_topup below) and are split on
    # Paystack by the wallet_topup split rule; spends create a normal payment
    # via create_manual_payment(gateway_name="wallet") with no allocation,
    # since that money was already split at top-up. The `wallets.balance` column is a cache — `wallet_transactions`
    # is the source of truth, so balance is always reconstructable.
    # ------------------------------------------------------------------

    async def list_payments(
        self,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        start: Optional[date] = None,
        end: Optional[date] = None,
        type_code: Optional[str] = None,
        channel: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Every payment, newest first, optionally filtered by status, club-day
        range (start/end), payment type code, channel (paystack | manual |
        wallet | wallet_credit, as in the financial report) and a
        search over reference, ids, payment type and the payer's name/email --
        the admin Payments page. This used to ride on the generic
        /{collection}/ admin endpoint (GET /payments/ falling through to
        it, since this module never had its own bare list route), which
        requires the "admin" role specifically and excludes "staff" --
        even though the admin frontend's own sidebar shows Payments to
        staff accounts too."""
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size

        conditions = []
        params: List[Any] = []
        if status:
            if is_payment_successful(status):
                # "completed" and legacy "success" rows are the same state.
                conditions.append(f"p.status = ANY(${len(params) + 1}::text[])")
                params.append(sorted(PAYMENT_SUCCESS_STATUSES))
            elif status == "pending_or_processing":
                conditions.append(f"p.status = ANY(${len(params) + 1}::text[])")
                params.append(["pending", "processing"])
            else:
                conditions.append(f"p.status = ${len(params) + 1}")
                params.append(status)
        day = "(COALESCE(p.paid_at, p.created_at) AT TIME ZONE 'Africa/Lagos')::date"
        if start:
            conditions.append(f"{day} >= ${len(params) + 1}")
            params.append(start)
        if end:
            conditions.append(f"{day} <= ${len(params) + 1}")
            params.append(end)
        if type_code:
            conditions.append(f"COALESCE(pt.code, p.metadata->>'payment_type') = ${len(params) + 1}")
            params.append(type_code)
        channel_sql = {
            "paystack": "LOWER(g.name) = 'paystack'",
            "wallet": "LOWER(g.name) = 'wallet' AND LOWER(COALESCE(p.method, '')) = 'wallet'",
            "wallet_credit": "LOWER(g.name) = 'wallet' AND LOWER(COALESCE(p.method, '')) <> 'wallet'",
            "manual": "LOWER(COALESCE(g.name, '')) NOT IN ('paystack', 'wallet', 'apple_iap')",
        }
        if channel:
            if channel not in channel_sql:
                raise Error("Unknown channel", 400)
            conditions.append(
                f"EXISTS (SELECT 1 FROM payment_gateways g WHERE g.id = p.gateway_id AND {channel_sql[channel]})"
            )
        term = (search or "").strip()
        digits = term.replace(",", "").replace("₦", "").replace("NGN", "").strip()
        if term:
            n = len(params) + 1
            amount_match = ""
            try:
                params_amount = Decimal(digits)
                amount_match = f" OR p.amount = ${n + 1}"
            except (InvalidOperation, ValueError):
                params_amount = None
            conditions.append(
                f"""(p.reference ILIKE ${n} OR p.id::text ILIKE ${n}
                    OR p.gateway_transaction_id ILIKE ${n} OR pt.name ILIKE ${n}
                    OR p.metadata::text ILIKE ${n}
                    OR EXISTS (
                        SELECT 1 FROM accounts a
                        WHERE a.id::text = COALESCE(p.metadata->>'payer_account_id', p.metadata->>'account_id')
                          AND (concat_ws(' ', a.first_name, a.last_name) ILIKE ${n} OR a.email ILIKE ${n}
                               OR a.membership_number ILIKE ${n})
                    ){amount_match})"""
            )
            escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params.append(f"%{escaped}%")
            if params_amount is not None:
                params.append(params_amount)
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        rows = await self.db.select(
            f"""
            SELECT p.*, pt.name AS payment_type_name, pt.code AS payment_type_code,
                   payer.id AS account_id,
                   NULLIF(TRIM(CONCAT_WS(' ', payer.title, payer.first_name, payer.last_name)), '') AS payer_name
            FROM payments p
            LEFT JOIN payment_types pt ON pt.id = p.payment_type_id
            LEFT JOIN accounts payer ON payer.id::text = COALESCE(p.metadata->>'payer_account_id', p.metadata->>'account_id')
            {where_clause}
            ORDER BY p.created_at DESC
            LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
            """,
            (*params, page_size, offset),
        )
        total_rows = await self.db.select(
            f"SELECT COUNT(*) AS total FROM payments p LEFT JOIN payment_types pt ON pt.id = p.payment_type_id {where_clause}",
            tuple(params),
        )
        total = int(total_rows[0]["total"]) if total_rows else 0
        data = []
        for r in rows or []:
            row = dict(r)
            row["status"] = normalize_payment_status(row.get("status"))
            data.append(row)
        return {
            "data": data,
            "meta": {"page": page, "page_size": page_size, "total": total},
        }

    async def list_account_payments(
        self, account_id: str, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """All payments tied to this account (green fees, tee times,
        membership, wallet top-ups, ...) for the admin account-detail view.
        Payments don't carry a direct account_id column -- it lives in
        metadata, set by every payment-creating path in this file."""
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size
        rows = await self.db.select(
            """
            SELECT p.*, pt.name AS payment_type_name, pt.code AS payment_type_code
            FROM payments p
            LEFT JOIN payment_types pt ON pt.id = p.payment_type_id
            WHERE p.metadata->>'account_id' = $1
            ORDER BY p.created_at DESC
            LIMIT $2 OFFSET $3
            """,
            (account_id, page_size, offset),
        )
        total_rows = await self.db.select(
            "SELECT COUNT(*) AS total FROM payments WHERE metadata->>'account_id' = $1",
            (account_id,),
        )
        total = int(total_rows[0]["total"]) if total_rows else 0
        return {
            "data": [dict(r) for r in rows],
            "meta": {"page": page, "page_size": page_size, "total": total},
        }

    async def get_or_create_wallet(self, account_id: str) -> Dict[str, Any]:
        rows = await self.db.select(
            "SELECT * FROM wallets WHERE account_id = $1", (account_id,)
        )
        if rows:
            return dict(rows[0])
        rows = await self.db.select(
            """
            INSERT INTO wallets (account_id) VALUES ($1)
            ON CONFLICT (account_id) DO UPDATE SET account_id = EXCLUDED.account_id
            RETURNING *
            """,
            (account_id,),
        )
        return dict(rows[0])

    async def get_wallet_balance(self, account_id: str) -> Dict[str, Any]:
        wallet = await self.get_or_create_wallet(account_id)
        return {
            "balance": float(wallet["balance"]),
            "currency": wallet["currency"],
        }

    async def list_wallet_transactions(
        self, account_id: str, page: int = 1, page_size: int = 20, *, movement: Optional[str] = None
    ) -> Dict[str, Any]:
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size
        if movement is not None:
            ledger = """
                SELECT wt.*, CASE
                    WHEN wt.type = 'refund' THEN 'refund'
                    WHEN wt.type = 'debit' AND wt.payment_id IS NOT NULL THEN 'payment'
                    WHEN wt.type = 'debit' THEN 'staff_debit'
                    WHEN LOWER(pg.name) = 'paystack' THEN 'topup'
                    ELSE 'staff_credit'
                END AS movement
                FROM wallet_transactions wt
                LEFT JOIN payments p ON p.id = wt.payment_id
                LEFT JOIN payment_gateways pg ON pg.id = p.gateway_id
                WHERE wt.account_id = $1
            """
            filtered = f"FROM ({ledger}) AS ledger WHERE ($2 = 'all' OR movement = $2)"
            rows = await self.db.select(
                f"SELECT * {filtered} ORDER BY created_at DESC, id DESC LIMIT $3 OFFSET $4",
                (account_id, movement, page_size, offset),
            )
            total_rows = await self.db.select(f"SELECT COUNT(*) AS total {filtered}", (account_id, movement))
            return {
                "data": [dict(r) for r in rows],
                "meta": {"page": page, "page_size": page_size, "total": int(total_rows[0]["total"])},
            }
        rows = await self.db.select(
            """
            SELECT * FROM wallet_transactions
            WHERE account_id = $1
            ORDER BY created_at DESC
            LIMIT $2 OFFSET $3
            """,
            (account_id, page_size, offset),
        )
        total_rows = await self.db.select(
            "SELECT COUNT(*) AS total FROM wallet_transactions WHERE account_id = $1",
            (account_id,),
        )
        total = int(total_rows[0]["total"]) if total_rows else 0
        return {
            "data": [dict(r) for r in rows],
            "meta": {"page": page, "page_size": page_size, "total": total},
        }

    async def credit_wallet(
        self,
        account_id: str,
        amount: float,
        payment_id: Optional[str] = None,
        notes: Optional[str] = None,
        transaction_type: str = "topup",
    ) -> Dict[str, Any]:
        if amount is None or float(amount) <= 0:
            raise Error("Invalid wallet credit amount", 400)
        async with self.db.transaction():
            await self.get_or_create_wallet(account_id)
            rows = await self.db.select(
                "SELECT balance FROM wallets WHERE account_id = $1 FOR UPDATE",
                (account_id,),
            )
            new_balance = Decimal(str(rows[0]["balance"])) + Decimal(str(amount))
            await self.db.commit(
                "UPDATE wallets SET balance = $1, updated_at = CURRENT_TIMESTAMP WHERE account_id = $2",
                (new_balance, account_id),
            )
            tx_rows = await self.db.select(
                """
                INSERT INTO wallet_transactions
                    (account_id, type, amount, balance_after, payment_id, notes)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING *
                """,
                (account_id, transaction_type, Decimal(str(amount)), new_balance, payment_id, notes),
            )
        return {"balance": float(new_balance), "transaction": dict(tx_rows[0])}

    async def debit_wallet(
        self,
        account_id: str,
        amount: float,
        payment_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        if amount is None or float(amount) <= 0:
            raise Error("Invalid wallet debit amount", 400)
        async with self.db.transaction():
            await self.get_or_create_wallet(account_id)
            rows = await self.db.select(
                "SELECT balance FROM wallets WHERE account_id = $1 FOR UPDATE",
                (account_id,),
            )
            current_balance = Decimal(str(rows[0]["balance"]))
            amount_decimal = Decimal(str(amount))
            if current_balance < amount_decimal:
                raise Error("Insufficient wallet balance", 400)
            new_balance = current_balance - amount_decimal
            await self.db.commit(
                "UPDATE wallets SET balance = $1, updated_at = CURRENT_TIMESTAMP WHERE account_id = $2",
                (new_balance, account_id),
            )
            tx_rows = await self.db.select(
                """
                INSERT INTO wallet_transactions
                    (account_id, type, amount, balance_after, payment_id, notes)
                VALUES ($1, 'debit', $2, $3, $4, $5)
                RETURNING *
                """,
                (account_id, amount_decimal, new_balance, payment_id, notes),
            )
        await self._maybe_notify_low_wallet_balance(account_id, new_balance)
        return {"balance": float(new_balance), "transaction": dict(tx_rows[0])}

    async def _maybe_notify_low_wallet_balance(
        self, account_id: str, balance: Decimal
    ) -> None:
        """Nudges the golfer to top up once their wallet drops below the
        threshold — at most once a day per account, so a run of small debits
        while already low doesn't spam them repeatedly."""
        threshold = Decimal(str(config("WALLET_LOW_BALANCE_THRESHOLD", default="5000")))
        if balance > threshold:
            return
        try:
            from src.services.notification import NotificationService

            today = datetime.utcnow().date().isoformat()
            await run_after_commit(
                NotificationService().publish_user_notification,
                user_id=str(account_id),
                notification_type="wallet_low_balance",
                title="Your TYB Wallet is running low",
                message=f"Your wallet balance is ₦{balance:,.2f}. Top up to keep booking tee times without interruption.",
                data={"balance": str(balance)},
                action_url="/wallet/topup",
                idempotency_key=f"wallet_low_balance:{account_id}:{today}",
                idempotency_ttl_seconds=86400,
            )
        except Exception as e:
            logger.error(f"Failed to send low wallet balance notification for {account_id}: {e}")

    async def initiate_wallet_topup(self, account_id: str, amount: float) -> Dict[str, Any]:
        """Starts a real Paystack charge for a wallet top-up — confirmed (and the
        wallet credited) via confirm_wallet_topup once Paystack verifies it,
        the same verify-then-credit shape every other payment in this app uses."""
        try:
            value = Decimal(str(amount))
        except (InvalidOperation, ValueError, TypeError):
            raise Error("Invalid top-up amount", 400)
        # Same range the app offers (NaN / Infinity fail the comparison).
        if not value.is_finite() or not (WALLET_TOPUP_MIN <= value <= WALLET_TOPUP_MAX):
            raise Error(f"Top up between \u20a6{WALLET_TOPUP_MIN:,} and \u20a6{WALLET_TOPUP_MAX:,}", 400)

        from src.utils.email_gate import require_verified_email

        account = await self.get_data("accounts", filters={"id": account_id})
        email = require_verified_email(account if isinstance(account, dict) else None)

        payment_type = await self.get_data(
            "payment_types", filters={"code": "wallet_topup"}, enrich=False
        )
        payment_type_id = None
        if payment_type and payment_type.get("data"):
            payment_type_id = payment_type["data"][0].get("id")
        if not payment_type_id:
            raise Error("Wallet top-up payment type is not configured", 500)

        return await self.initialize_payment(
            amount=float(amount),
            email=email,
            currency="NGN",
            gateway_name="paystack",
            metadata={"account_id": account_id, "purpose": "wallet_topup"},
            payment_type_id=payment_type_id,
            # Split on Paystack by the wallet_topup split rule, like every
            # Paystack payment; the wallet spend later isn't split again.
        )

    async def confirm_wallet_topup(self, payment_id: str) -> Dict[str, Any]:
        """Credits the wallet for a wallet_topup payment that Paystack has
        confirmed as paid. Idempotent under concurrency (webhook + client
        verify on different workers): the payment row is locked for the whole
        credit transaction, and the partial unique index
        wallet_transactions_topup_payment_id_key turns any remaining race into
        a unique violation that is reported as "already credited"."""
        try:
            async with self._atomic():
                payment_rows = await self.db.select(
                    "SELECT * FROM payments WHERE id = $1 FOR UPDATE", (payment_id,)
                )
                if not payment_rows:
                    raise Error("Payment not found", 404)
                payment = dict(payment_rows[0])

                if not is_payment_successful(payment.get("status")):
                    return {"skipped": "payment is not completed"}

                already_credited = await self.db.select(
                    "SELECT id FROM wallet_transactions WHERE payment_id = $1 AND type = 'topup'",
                    (payment_id,),
                )
                if already_credited:
                    return {"already_credited": True}

                metadata = payment.get("metadata") or {}
                if isinstance(metadata, str):
                    try:
                        metadata = json.loads(metadata)
                    except Exception:
                        metadata = {}
                account_id = metadata.get("account_id")
                if not account_id:
                    return {"skipped": "no account_id in payment metadata"}

                result = await self.credit_wallet(
                    account_id=account_id,
                    amount=float(payment["amount"]),
                    payment_id=payment_id,
                    notes="Wallet top-up via Paystack",
                    transaction_type="topup",
                )
        except Exception as exc:
            if _is_unique_violation(exc):
                logger.info(f"Wallet top-up {payment_id} already credited (unique index)")
                return {"already_credited": True}
            raise

        await self._notify_wallet_deposit(
            account_id=account_id,
            amount=float(payment["amount"]),
            balance=float(result["balance"]),
            payment_reference=payment.get("reference") or f"PAY-{payment_id[:8]}",
            payment_id=payment_id,
            payment_date=str(
                payment.get("paid_at") or payment.get("updated_at") or ""
            ),
            payment_method=payment.get("channel") or "Card / Bank transfer",
        )
        return {"already_credited": False, **result}

    async def _notify_wallet_deposit(
        self,
        *,
        account_id: str,
        amount: float,
        balance: float,
        payment_reference: str,
        payment_id: str,
        payment_date: str,
        payment_method: str,
    ) -> None:
        """Notifies the golfer (in-app push + deposit receipt email) when their
        own top-up lands. Uses the `wallet_deposit` type so the receipt is the
        self-service deposit template, never the admin-credit one. Failures are
        swallowed so a flaky email can't fail a real deposit."""
        try:
            from src.services.notification import NotificationService

            await run_after_commit(
                NotificationService().publish_user_notification,
                user_id=str(account_id),
                notification_type="wallet_deposit",
                title="Deposit received",
                message=f"Your deposit of ₦{amount:,.2f} was added to your wallet. Your new balance is ₦{balance:,.2f}.",
                data={
                    "payment_amount": f"₦{amount:,.2f}",
                    "new_balance": f"₦{balance:,.2f}",
                    "payment_reference": payment_reference,
                    "payment_status": "Successful",
                    "payment_date": payment_date or datetime.utcnow().isoformat(),
                    "payment_method": payment_method,
                },
                action_url="/wallet",
                send_email=True,
                idempotency_key=f"wallet_deposit:{payment_id}",
            )
        except Exception as e:
            logger.error(
                f"Failed to send wallet deposit notification for {account_id}: {e}"
            )

    async def admin_credit_wallet(
        self,
        account_id: str,
        amount: float,
        caption: Optional[str] = None,
        created_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Admin-manual wallet credit. Records a completed `wallet_topup`
        payment (so the credit shows up in payment records and reports) and
        then credits the golfer's wallet, with the admin's caption stored as
        the wallet transaction note. Idempotent in the same way self-managed
        top-ups are: the credit is tied to a payment row, so a payment can
        never credit a wallet twice."""
        if amount is None or float(amount) <= 0:
            raise Error("Invalid wallet credit amount", 400)

        account_rows = await self.db.select(
            "SELECT id FROM accounts WHERE id = $1", (account_id,)
        )
        if not account_rows:
            raise Error("Account not found", 404)

        payment_type = await self.get_data(
            "payment_types", filters={"code": "wallet_topup"}, enrich=False
        )
        payment_type_id = None
        if payment_type and payment_type.get("data"):
            payment_type_id = payment_type["data"][0].get("id")
        if not payment_type_id:
            raise Error("Wallet top-up payment type is not configured", 500)

        caption_note = (caption or "").strip() or "Wallet credit (admin)"
        payment = await self.create_manual_payment(
            amount=float(amount),
            payment_type_id=payment_type_id,
            currency="NGN",
            method="manual",
            account_id=account_id,
            metadata={"account_id": account_id, "purpose": "wallet_admin_credit"},
            notes=caption_note,
            created_by=created_by,
            gateway_name="wallet",
        )

        result = await self.credit_wallet(
            account_id=account_id,
            amount=float(amount),
            payment_id=payment["payment_id"],
            notes=caption_note,
            transaction_type="topup",
        )

        await self._notify_wallet_admin_credit(
            account_id=account_id,
            amount=float(amount),
            balance=float(result["balance"]),
            payment_reference=payment["payment_reference"],
            payment_id=payment["payment_id"],
            caption=caption_note,
            created_by=created_by,
        )
        return {
            **result,
            "payment_id": payment["payment_id"],
            "payment_reference": payment["payment_reference"],
        }

    async def admin_debit_wallet(
        self,
        account_id: str,
        amount: float,
        caption: Optional[str] = None,
        created_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Admin-manual wallet debit -- the correction/adjustment counterpart
        to admin_credit_wallet, for reversing a mistaken credit or clawing
        back a balance without a payment behind it. Not a payment record
        (nothing was paid), just a wallet_transactions row carrying the
        admin's caption, same as a credit's caption does."""
        if amount is None or float(amount) <= 0:
            raise Error("Invalid wallet debit amount", 400)

        account_rows = await self.db.select(
            "SELECT id FROM accounts WHERE id = $1", (account_id,)
        )
        if not account_rows:
            raise Error("Account not found", 404)

        caption_note = (caption or "").strip() or "Wallet debit (admin)"
        result = await self.debit_wallet(
            account_id=account_id,
            amount=float(amount),
            notes=caption_note,
        )

        await self._notify_wallet_admin_debit(
            account_id=account_id,
            amount=float(amount),
            balance=float(result["balance"]),
            transaction_id=result["transaction"]["id"],
            caption=caption_note,
            created_by=created_by,
        )
        return result

    async def _notify_wallet_admin_debit(
        self,
        *,
        account_id: str,
        amount: float,
        balance: float,
        transaction_id: str,
        caption: str,
        created_by: Optional[str],
    ) -> None:
        """Notifies the debited golfer (in-app push + receipt email) and the
        club's admins (receipt email) whenever an admin manually debits a
        wallet. Idempotent per transaction, so a debit can never
        double-notify."""
        try:
            from src.services.notification import NotificationService

            debited_by_name = None
            debited_by_email = None
            if created_by:
                admin_rows = await self.db.select(
                    "SELECT email, first_name, last_name FROM accounts WHERE id = $1",
                    (created_by,),
                )
                if admin_rows:
                    admin_row = admin_rows[0]
                    debited_by_email = admin_row.get("email")
                    debited_by_name = " ".join(
                        part
                        for part in (
                            admin_row.get("first_name"),
                            admin_row.get("last_name"),
                        )
                        if part
                    ).strip()

            golfer_rows = await self.db.select(
                "SELECT email, first_name, last_name FROM accounts WHERE id = $1",
                (account_id,),
            )
            golfer = golfer_rows[0] if golfer_rows else {}
            golfer_email = golfer.get("email")
            golfer_name = (
                " ".join(
                    part
                    for part in (golfer.get("first_name"), golfer.get("last_name"))
                    if part
                ).strip()
                or golfer_email
                or "Golfer"
            )

            notification_service = NotificationService()
            debited_at = datetime.utcnow().isoformat()
            data = {
                "payment_amount": f"₦{amount:,.2f}",
                "payment_status": "Completed",
                "payment_date": debited_at,
                "debited_by": debited_by_name or "TYB Admin",
                "debited_by_email": debited_by_email,
                "caption": caption,
                "new_balance": f"₦{balance:,.2f}",
            }

            # Golfer: in-app push + receipt email.
            await notification_service.publish_user_notification(
                user_id=str(account_id),
                notification_type="wallet_debit",
                title="Your wallet was adjusted by the club",
                message=(
                    f"The club took ₦{amount:,.2f} from your TYB wallet"
                    + (f" ({caption})" if caption else "")
                    + f". This is not a booking payment. New balance: ₦{balance:,.2f}."
                ),
                data=data,
                action_url="/wallet",
                send_email=True,
                idempotency_key=f"wallet_admin_debit:{transaction_id}",
            )

            # Admins: receipt email, independent of the golfer's email
            # preferences/delivery so the club always has a record.
            if golfer_email:
                await notification_service._send_admin_payment_notification(
                    notification_type="wallet_debit",
                    template_variables={
                        **data,
                        "subject": "Wallet Debit Recorded",
                    },
                    user_email=golfer_email,
                    user_name=golfer_name,
                    extra_admin_emails=[debited_by_email],
                )
        except Exception as e:
            logger.error(
                f"Failed to notify wallet debit account_id={account_id} "
                f"transaction_id={transaction_id} error={e}"
            )

    async def _notify_wallet_admin_credit(
        self,
        *,
        account_id: str,
        amount: float,
        balance: float,
        payment_reference: str,
        payment_id: str,
        caption: str,
        created_by: Optional[str],
    ) -> None:
        """Notifies the credited golfer (in-app push + receipt email) and the
        club's admins (receipt email) whenever an admin manually credits a
        wallet. Idempotent per payment, so a credit can never double-notify."""
        try:
            from src.services.notification import NotificationService

            credited_by_name = None
            credited_by_email = None
            if created_by:
                admin_rows = await self.db.select(
                    "SELECT email, first_name, last_name FROM accounts WHERE id = $1",
                    (created_by,),
                )
                if admin_rows:
                    admin_row = admin_rows[0]
                    credited_by_email = admin_row.get("email")
                    credited_by_name = " ".join(
                        part
                        for part in (
                            admin_row.get("first_name"),
                            admin_row.get("last_name"),
                        )
                        if part
                    ).strip()

            golfer_rows = await self.db.select(
                "SELECT email, first_name, last_name FROM accounts WHERE id = $1",
                (account_id,),
            )
            golfer = golfer_rows[0] if golfer_rows else {}
            golfer_email = golfer.get("email")
            golfer_name = (
                " ".join(
                    part
                    for part in (golfer.get("first_name"), golfer.get("last_name"))
                    if part
                ).strip()
                or golfer_email
                or "Golfer"
            )

            notification_service = NotificationService()
            paid_at = datetime.utcnow().isoformat()
            data = {
                "payment_amount": f"₦{amount:,.2f}",
                "payment_reference": payment_reference,
                "payment_status": "Completed",
                "payment_date": paid_at,
                "credited_by": credited_by_name or "TYB Admin",
                "credited_by_email": credited_by_email,
                "caption": caption,
                "new_balance": f"₦{balance:,.2f}",
            }

            # Golfer: in-app push + receipt email.
            await notification_service.publish_user_notification(
                user_id=str(account_id),
                notification_type="wallet_credit",
                title="Wallet Credited",
                message=(
                    f"Your TYB wallet was credited with ₦{amount:,.2f}. "
                    f"New balance: ₦{balance:,.2f}."
                ),
                data=data,
                action_url="/wallet",
                send_email=True,
                idempotency_key=f"wallet_credit:{payment_id}",
            )

            # Admins: receipt email, independent of the golfer's email
            # preferences/delivery so the club always has a record.
            if golfer_email:
                await notification_service._send_admin_payment_notification(
                    notification_type="wallet_credit",
                    template_variables={
                        **data,
                        "subject": "Wallet Credit Recorded",
                    },
                    user_email=golfer_email,
                    user_name=golfer_name,
                    extra_admin_emails=[credited_by_email],
                )
        except Exception as e:
            logger.error(
                f"Failed to notify wallet credit account_id={account_id} "
                f"payment_id={payment_id} error={e}"
            )

    async def pay_from_wallet(
        self,
        account_id: str,
        amount: float,
        payment_type_id: str,
        metadata: Optional[Dict[str, Any]] = None,
        account_allocations: Optional[List[Dict[str, Any]]] = None,
        notes: Optional[str] = None,
        refund_on_failure: bool = True,
    ) -> Dict[str, Any]:
        """Pays for something (a tee-time booking, a green fee) out of the
        golfer's wallet balance instead of a live Paystack charge. Debits the
        wallet first — if that fails (insufficient funds) nothing else
        happens — then records a normal, already-settled payment through the
        same path create_manual_payment uses (not allocated again: the
        top-up was already split on Paystack). Returns the same shape
        initialize_payment()/create_external_payment() do, with
        authorization_url always None since there's nothing left to redirect
        to — the payment is already complete."""
        debit = await self.debit_wallet(account_id, amount, notes=notes or "Paid from wallet")
        try:
            manual = await self.create_manual_payment(
                amount=amount,
                payment_type_id=payment_type_id,
                method="wallet",
                gateway_name="wallet",
                account_id=account_id,
                metadata=metadata,
                notes=notes,
                account_allocations=account_allocations,
                created_by=account_id,
            )
        except Exception:
            if not refund_on_failure:
                # Caller runs debit + payment + what it pays for in one
                # transaction; its rollback undoes the debit.
                raise
            # The payment side failed after the debit succeeded — refund the
            # wallet immediately rather than leave a golfer's balance gone
            # with nothing to show for it.
            await self.credit_wallet(
                account_id,
                amount,
                notes="Refund: wallet debit succeeded but payment recording failed",
                transaction_type="refund",
            )
            raise

        payment_id = manual["payment_id"]
        await self.db.commit(
            "UPDATE wallet_transactions SET payment_id = $1 WHERE id = $2",
            (payment_id, debit["transaction"]["id"]),
        )

        return {
            "payment_id": payment_id,
            "payment_reference": manual["payment_reference"],
            "authorization_url": None,
            "access_code": None,
            "status": "success",
            "amount": amount,
            "currency": "NGN",
            "wallet_balance": debit["balance"],
        }

    async def _prepare_manual_membership_target(
        self,
        *,
        account_id: Optional[str],
        tybid: Optional[str],
        membership_plan_id: Optional[str],
        auto_renewal: bool = False,
    ) -> Dict[str, Any]:
        if not membership_plan_id:
            raise Error(
                "membership_plan_id is required for manual membership payments", 400
            )

        account = await self._resolve_account_by_identifier(
            account_id=account_id,
            tybid=tybid,
        )
        account_id = str(account.get("id"))

        plan = self._first_row(
            await self.get_data(
                "membership_plans", filters={"id": str(membership_plan_id)}
            )
        )
        if not plan or not bool(plan.get("is_active", True)):
            raise Error("Invalid membership plan", 400)

        # Calendar-year membership rules (new row per paid year, renewal from
        # 1 Nov, no overlapping active rows); see
        # src/modules/membership/period.py.
        from src.modules.membership.period import (
            create_pending_membership,
            get_active_rows,
            resolve_coverage_year,
        )
        from src.modules.membership.active import club_today

        today = club_today()
        coverage_year = resolve_coverage_year(
            today, await get_active_rows(self.db, account_id, today)
        )

        # No TYBID here: starting a checkout doesn't make anyone a member.
        # Activation issues it once the payment succeeds.

        membership_id = await create_pending_membership(
            self.db,
            account_id=account_id,
            membership_plan_id=str(membership_plan_id),
            year=coverage_year,
            today=today,
            auto_renewal=bool(auto_renewal),
            payment_id=None,
        )

        return {
            "target_type": "membership",
            "target_id": membership_id,
            "amount": float(
                plan.get("final_price")
                or plan.get("base_price")
                or plan.get("renewal_fee")
                or 0
            ),
            "metadata": {
                "membership_plan_id": str(membership_plan_id),
                "subscription_type": "membership",
                "account_id": account_id,
            },
        }

    async def _tournament_entry_fee_for_account(
        self, account_id: Optional[str], tournament: Dict[str, Any]
    ) -> float:
        """The tournament's member / non-member entry fee for this account
        (membership on the tournament start date), via TournamentService."""
        from src.modules.tournament.service import TournamentService

        service = TournamentService(self.db)
        is_member = (
            await service.is_member_for_tournament(str(account_id), tournament)
            if account_id
            else False
        )
        return float(TournamentService.entry_fee_for(tournament, is_member))

    async def _prepare_manual_tournament_target(
        self,
        *,
        account_id: Optional[str],
        tybid: Optional[str],
        tournament_id: Optional[str],
        created_by: Optional[str],
        registration_role: str = "player",
        registration_roles: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        if not tournament_id:
            raise Error(
                "tournament_id is required for manual tournament payments", 400
            )

        account = await self._resolve_account_by_identifier(
            account_id=account_id,
            tybid=tybid,
        )
        account_id = str(account.get("id"))
        tournament_id = str(tournament_id)

        tournament = self._first_row(
            await self.get_data("tournaments", filters={"id": tournament_id})
        )
        if not tournament:
            raise Error("Tournament not found", 404)

        from src.modules.tournament.manager import TournamentManager

        registration = await TournamentManager(self.db).service._register_account_to_tournament(
            tournament_id=tournament_id,
            account_id=account_id,
            status="confirmed",
            payment_status="pending",
            source="admin",
            registered_by_admin=True,
            approved_by=str(created_by) if created_by else None,
            approval_note="Manual payment entry",
            registration_role=registration_role,
            registration_roles=registration_roles,
        )

        return {
            "target_type": "tournament_registration",
            "target_id": str(registration["id"]),
            "amount": await self._tournament_entry_fee_for_account(account_id, tournament),
            "metadata": {
                "tournament_id": tournament_id,
                "registration_role": registration_role,
                "account_id": account_id,
            },
        }

    async def _prepare_manual_green_fee_target(
        self,
        *,
        account_id: Optional[str],
        tybid: Optional[str],
        round_id: Optional[str],
        email: Optional[str] = None,
        phone_number: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not round_id:
            raise Error("round_id is required for manual green fee payments", 400)

        account = await self._resolve_or_create_guest_account(
            account_id=account_id,
            tybid=tybid,
            email=email,
            phone_number=phone_number,
            first_name=first_name,
            last_name=last_name,
        )
        account_id = str(account.get("id"))
        round_id = str(round_id)

        participant_rows = await self.db.select(
            """
            SELECT id, round_id, account_id, green_fee_amount, payment_id, status, is_guest
            FROM round_participants
            WHERE round_id = $1 AND account_id = $2
            LIMIT 1
            """,
            (round_id, account_id),
        )
        participant = dict(participant_rows[0]) if participant_rows else None

        from src.modules.round.manager import RoundManager

        green_fee_amount = await RoundManager(
            self.db
        ).service.resolve_guest_green_fee_amount(
            round_id=round_id,
            account_id=account_id,
            participant=participant,
            email=account.get("email"),
        )

        if participant:
            if float(participant.get("green_fee_amount") or 0) != float(
                green_fee_amount
            ):
                await self.db.commit(
                    """
                    UPDATE round_participants
                    SET green_fee_amount = $1, updated_at = NOW()
                    WHERE id = $2
                    """,
                    (float(green_fee_amount), str(participant.get("id"))),
                )
        else:
            inserted = await self.db.select(
                """
                INSERT INTO round_participants (
                    round_id, account_id, starting_hole, status, is_guest, green_fee_amount
                )
                VALUES ($1, $2, 1, 'active', $3, $4)
                RETURNING id
                """,
                (
                    round_id,
                    account_id,
                    bool(account.get("is_guest")),
                    float(green_fee_amount),
                ),
            )
            participant = {"id": inserted[0]["id"]}

        return {
            "target_type": "round_participant",
            "target_id": str(participant["id"]),
            "amount": float(green_fee_amount),
            "metadata": {
                "round_id": round_id,
                "account_id": account_id,
                "payment_type": "green_fee",
            },
        }

    async def create_manual_payment_entry(
        self,
        *,
        payment_for: Optional[str] = None,
        target_type: Optional[str] = None,
        target_id: Optional[str] = None,
        amount: Optional[float] = None,
        currency: str = "NGN",
        method: str = "cash",
        notes: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        account_allocations: Optional[List[Dict[str, Any]]] = None,
        created_by: Optional[str] = None,
        account_id: Optional[str] = None,
        tybid: Optional[str] = None,
        tee_time_id: Optional[str] = None,
        players_count: Optional[int] = None,
        special_requests: Optional[str] = None,
        auto_check_in: bool = False,
        check_in_notes: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        phone_number: Optional[str] = None,
        email: Optional[str] = None,
        membership_plan_id: Optional[str] = None,
        auto_renewal: bool = False,
        tournament_id: Optional[str] = None,
        registration_role: str = "player",
        registration_roles: Optional[List[str]] = None,
        round_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        normalized_type = self._normalize_manual_target_type(
            target_type or payment_for
        )
        metadata = dict(metadata or {})

        if normalized_type == "tee_time_booking" and tee_time_id and not target_id:
            from src.modules.tee_time.manager import TeeTimeManager

            return await TeeTimeManager(self.db).starter_book_tee_time(
                tee_time_id=str(tee_time_id),
                payload={
                    "account_id": account_id,
                    "tybid": tybid,
                    "first_name": first_name,
                    "last_name": last_name,
                    "phone_number": phone_number,
                    "email": email,
                    "players_count": players_count or 1,
                    "amount": amount,
                    "method": method,
                    "notes": notes,
                    "special_requests": special_requests,
                    "auto_check_in": auto_check_in,
                    "check_in_notes": check_in_notes,
                },
                created_by=str(created_by or ""),
            )

        if target_id:
            return await self.create_linked_manual_payment(
                target_type=normalized_type,
                target_id=str(target_id),
                amount=amount,
                currency=currency,
                method=method,
                notes=notes,
                metadata=metadata,
                account_allocations=account_allocations,
                created_by=created_by,
            )

        if normalized_type == "membership":
            target = await self._prepare_manual_membership_target(
                account_id=account_id,
                tybid=tybid,
                membership_plan_id=membership_plan_id,
                auto_renewal=auto_renewal,
            )
        elif normalized_type == "tournament_registration":
            target = await self._prepare_manual_tournament_target(
                account_id=account_id,
                tybid=tybid,
                tournament_id=tournament_id,
                created_by=created_by,
                registration_role=registration_role,
                registration_roles=registration_roles,
            )
        elif normalized_type == "round_participant":
            target = await self._prepare_manual_green_fee_target(
                account_id=account_id,
                tybid=tybid,
                round_id=round_id,
                email=email,
                phone_number=phone_number,
                first_name=first_name,
                last_name=last_name,
            )
        else:
            raise Error(
                "Provide target_id, or use payment_for with the required workflow identifiers.",
                400,
            )

        return await self.create_linked_manual_payment(
            target_type=target["target_type"],
            target_id=target["target_id"],
            amount=amount if amount is not None else target.get("amount"),
            currency=currency,
            method=method,
            notes=notes,
            metadata={**target.get("metadata", {}), **metadata},
            account_allocations=account_allocations,
            created_by=created_by,
        )

    async def create_linked_manual_payment(
        self,
        target_type: str,
        target_id: str,
        amount: Optional[float] = None,
        currency: str = "NGN",
        method: str = "cash",
        notes: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        account_allocations: Optional[List[Dict[str, Any]]] = None,
        created_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        kwargs = dict(
            target_type=target_type,
            target_id=target_id,
            amount=amount,
            currency=currency,
            method=method,
            notes=notes,
            metadata=metadata,
            account_allocations=account_allocations,
            created_by=created_by,
        )
        if self._normalize_manual_target_type(target_type) == "tee_time_booking":
            # Booking row lock, payment insert, link and confirmation commit
            # (or roll back) together.
            async with self.db.transaction():
                return await self._create_linked_manual_payment(**kwargs)
        return await self._create_linked_manual_payment(**kwargs)

    async def _create_linked_manual_payment(
        self,
        target_type: str,
        target_id: str,
        amount: Optional[float] = None,
        currency: str = "NGN",
        method: str = "cash",
        notes: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        account_allocations: Optional[List[Dict[str, Any]]] = None,
        created_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        target_type = self._normalize_manual_target_type(target_type)
        metadata = dict(metadata or {})

        payment_type_code = None
        resolved_amount = amount
        account_id = None
        finalize_result: Optional[Dict[str, Any]] = None

        if target_type == "tee_time_booking":
            locked = await self.db.select(
                "SELECT * FROM tee_time_bookings WHERE id = $1 FOR UPDATE",
                (target_id,),
            )
            booking = dict(locked[0]) if locked else None
            if not booking:
                raise Error("Tee time booking not found", 404)
            booking_status = str(booking.get("booking_status") or "").strip().lower()
            if booking_status != "pending":
                raise Error(
                    f"Only pending bookings can take a manual payment (booking is {booking_status or 'unknown'})",
                    400,
                )
            if booking.get("payment_id"):
                raise Error("This booking already has a payment linked", 409)
            payment_type_code = "tee_time"
            resolved_amount = (
                resolved_amount
                if resolved_amount is not None
                else float(booking.get("total_price") or 0)
            )
            account_id = str(booking.get("account_id") or "")
            metadata.update(
                {
                    "booking_id": str(booking.get("id")),
                    "tee_time_id": str(booking.get("tee_time_id")),
                    "account_id": account_id,
                    "booking_type": "tee_time",
                }
            )
        elif target_type == "round_participant":
            participant = await self.db.select(
                """
                SELECT id, round_id, account_id, green_fee_amount, payment_id
                FROM round_participants
                WHERE id = $1
                LIMIT 1
                """,
                (target_id,),
            )
            if not participant:
                raise Error("Round participant not found", 404)
            participant = dict(participant[0])
            payment_type_code = "green_fee"
            resolved_amount = (
                resolved_amount
                if resolved_amount is not None
                else float(participant.get("green_fee_amount") or 0)
            )
            account_id = str(participant.get("account_id") or "")
            metadata.update(
                {
                    "participant_id": str(participant.get("id")),
                    "round_id": str(participant.get("round_id")),
                    "account_id": account_id,
                }
            )
        elif target_type in {"membership", "account_membership"}:
            membership = self._first_row(
                await self.get_data("account_memberships", filters={"id": target_id})
            )
            if not membership:
                raise Error("Membership not found", 404)
            payment_type_code = "membership"
            account_id = str(membership.get("account_id") or "")
            if resolved_amount is None:
                existing_payment = None
                if membership.get("payment_id"):
                    existing_payment = self._first_row(
                        await self.get_data(
                            "payments", filters={"id": membership.get("payment_id")}
                        )
                    )
                if existing_payment:
                    resolved_amount = float(existing_payment.get("amount") or 0)
                else:
                    plan = self._first_row(
                        await self.get_data(
                            "membership_plans",
                            filters={"id": membership.get("membership_plan_id")},
                        )
                    )
                    resolved_amount = float(
                        (plan or {}).get("final_price")
                        or (plan or {}).get("base_price")
                        or 0
                    )
            metadata.update(
                {
                    "membership_id": str(membership.get("id")),
                    "membership_plan_id": str(
                        membership.get("membership_plan_id")
                    ),
                    "account_id": account_id,
                }
            )
        elif target_type == "tournament_registration":
            registration = self._first_row(
                await self.get_data(
                    "tournament_registrations", filters={"id": target_id}
                )
            )
            if not registration:
                raise Error("Tournament registration not found", 404)
            if str(registration.get("status") or "").strip().lower() == "cancelled":
                raise Error(
                    "Cancelled registrations cannot receive manual payments", 400
                )
            payment_type_code = "tournament"
            account_id = str(registration.get("account_id") or "")
            if resolved_amount is None:
                existing_payment = None
                if registration.get("payment_id"):
                    existing_payment = self._first_row(
                        await self.get_data(
                            "payments", filters={"id": registration.get("payment_id")}
                        )
                    )
                tournament = self._first_row(
                    await self.get_data(
                        "tournaments",
                        filters={"id": registration.get("tournament_id")},
                    )
                )
                resolved_amount = float(
                    (existing_payment or {}).get("amount")
                    or (
                        await self._tournament_entry_fee_for_account(account_id, tournament)
                        if tournament
                        else 0
                    )
                    or 0
                )
            metadata.update(
                {
                    "registration_id": str(registration.get("id")),
                    "tournament_id": str(registration.get("tournament_id")),
                    "account_id": account_id,
                    "registration_type": "tournament",
                }
            )
        else:
            raise Error("Unsupported target_type for linked manual payment", 400)

        if resolved_amount is None or float(resolved_amount) <= 0:
            raise Error("A positive amount is required for linked manual payment", 400)

        payment_type = self._first_row(
            await self.get_data("payment_types", filters={"code": payment_type_code})
        )
        if not payment_type:
            raise Error(
                f"Payment type not found for code '{payment_type_code}'", 404
            )

        created_payment = await self.create_manual_payment(
            amount=float(resolved_amount),
            payment_type_id=str(payment_type.get("id")),
            currency=currency,
            method=method,
            account_id=account_id,
            metadata=metadata,
            notes=notes,
            account_allocations=account_allocations,
            created_by=created_by,
        )
        payment_id = str(
            created_payment.get("payment_id") or created_payment.get("id")
        )

        if target_type == "tee_time_booking":
            from src.modules.tee_time.manager import TeeTimeManager

            linked = await self.db.select(
                """
                UPDATE tee_time_bookings
                SET payment_id = $1, updated_at = NOW()
                WHERE id = $2 AND payment_id IS NULL AND booking_status = 'pending'
                RETURNING id
                """,
                (payment_id, target_id),
            )
            if not linked:
                raise Error("This booking already has a payment linked", 409)
            finalize_result = await TeeTimeManager(self.db).confirm_payment_and_booking(
                str(target_id),
                provider="manual",
            )
        elif target_type == "round_participant":
            from src.modules.round.manager import RoundManager

            await self.db.commit(
                "UPDATE round_participants SET payment_id = $1, updated_at = NOW() WHERE id = $2",
                (payment_id, metadata.get("participant_id")),
            )
            finalize_result = await RoundManager(self.db).confirm_guest_payment(
                payment_id=payment_id,
                provider="manual",
            )
        elif target_type in {"membership", "account_membership"}:
            from src.modules.membership.manager import MembershipManager

            await self.update_data(
                "account_memberships", target_id, {"payment_id": payment_id}
            )
            finalize_result = await MembershipManager(
                self.db
            ).service.confirm_payment_and_activate(
                str(target_id),
                provider="manual",
            )
        elif target_type == "tournament_registration":
            await self.update_data(
                "tournament_registrations",
                target_id,
                {"payment_id": payment_id, "payment_status": "paid"},
            )
            finalize_result = {
                "registration_id": str(target_id),
                "payment_id": payment_id,
                "payment_status": "paid",
            }

        return {
            "target_type": target_type,
            "target_id": str(target_id),
            "payment": created_payment,
            "result": finalize_result,
        }
