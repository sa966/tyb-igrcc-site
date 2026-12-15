from datetime import datetime
from typing import Any, Dict, Optional

from decouple import Csv, config
from oguild.response import Error

from src.services.http import HttpService


class AppleIAPService:
    def __init__(self):
        self.shared_secret = config("APPLE_IAP_SHARED_SECRET", default=None)
        # Server-side truth for what a receipt must be for; never taken from the request.
        self.bundle_id = config("APPLE_IAP_BUNDLE_ID", default="com.tybigcc.aiq")
        self.product_ids = set(config("APPLE_IAP_PRODUCT_IDS", default="", cast=Csv()))
        self.allow_sandbox = config("ENV", default="prod") != "prod"
        self.production_url = config(
            "APPLE_IAP_VERIFY_RECEIPT_URL",
            default="https://buy.itunes.apple.com/verifyReceipt",
        )
        self.sandbox_url = config(
            "APPLE_IAP_SANDBOX_VERIFY_RECEIPT_URL",
            default="https://sandbox.itunes.apple.com/verifyReceipt",
        )
        self.http_service = HttpService(
            timeout=30.0,
            max_retries=2,
            retry_delay=1.0,
            backoff_factor=2.0,
        )

    async def _verify_with_url(
        self,
        url: str,
        receipt_data: str,
        password: Optional[str],
        exclude_old_transactions: bool,
    ) -> Dict[str, Any]:
        payload = {
            "receipt-data": receipt_data,
            "exclude-old-transactions": exclude_old_transactions,
        }
        if password:
            payload["password"] = password

        return await self.http_service.post_json(url, json=payload)

    async def verify_receipt(
        self,
        receipt_data: str,
        password: Optional[str] = None,
        exclude_old_transactions: bool = True,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not receipt_data:
            raise Error("receipt_data is required", 400)

        app_password = password or self.shared_secret
        response = await self._verify_with_url(
            self.production_url,
            receipt_data,
            app_password,
            exclude_old_transactions,
        )

        status = int(response.get("status", -1))
        if status == 21007:
            response = await self._verify_with_url(
                self.sandbox_url,
                receipt_data,
                app_password,
                exclude_old_transactions,
            )
            status = int(response.get("status", -1))
        elif status == 21008:
            response = await self._verify_with_url(
                self.production_url,
                receipt_data,
                app_password,
                exclude_old_transactions,
            )
            status = int(response.get("status", -1))

        if status != 0:
            raise Error(
                f"Apple receipt verification failed with status {status}",
                400,
            )

        if str(response.get("environment") or "").lower() == "sandbox" and not self.allow_sandbox:
            raise Error("Test (sandbox) Apple receipts are not accepted", 400)

        receipt = response.get("receipt") or {}
        bundle_id = receipt.get("bundle_id")
        if bundle_id != (expected_bundle_id or self.bundle_id):
            raise Error("Bundle identifier mismatch", 400)

        latest_receipt_info = response.get("latest_receipt_info") or []
        in_app = receipt.get("in_app") or []
        all_items = latest_receipt_info if latest_receipt_info else in_app
        if not all_items:
            raise Error("No in-app purchase item found in receipt", 400)

        def parse_ms(value: Optional[str]) -> int:
            if not value:
                return 0
            try:
                return int(value)
            except (TypeError, ValueError):
                return 0

        item = max(
            all_items,
            key=lambda x: parse_ms(x.get("expires_date_ms"))
            or parse_ms(x.get("purchase_date_ms")),
        )

        product_id = item.get("product_id")
        if expected_product_id and product_id != expected_product_id:
            raise Error("Product identifier mismatch", 400)
        # Fail closed: with no products configured, no receipt can pay for anything.
        if product_id not in self.product_ids:
            raise Error("This Apple product can't be used to pay", 400)
        if not item.get("transaction_id"):
            raise Error("Apple receipt has no transaction id", 400)

        def ms_to_iso(value: Optional[str]) -> Optional[str]:
            ms = parse_ms(value)
            if ms <= 0:
                return None
            return datetime.utcfromtimestamp(ms / 1000).isoformat() + "Z"

        return {
            "environment": response.get("environment"),
            "bundle_id": bundle_id,
            "product_id": product_id,
            "transaction_id": item.get("transaction_id"),
            "original_transaction_id": item.get("original_transaction_id"),
            "purchase_date": ms_to_iso(item.get("purchase_date_ms")),
            "expires_date": ms_to_iso(item.get("expires_date_ms")),
            "is_trial_period": str(item.get("is_trial_period", "false")).lower()
            == "true",
            "is_in_intro_offer_period": str(
                item.get("is_in_intro_offer_period", "false")
            ).lower()
            == "true",
            "raw_response": response,
        }
