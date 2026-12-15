"""Integration tests for the wallet system (balance, top-up, transactions,
and paying for a tee-time booking from wallet balance)."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestWallet:

    async def test_get_wallet_auto_creates_zero_balance(self, client: AsyncClient, golfer_headers: dict):
        """A fresh golfer has no wallet row yet — GET should auto-provision one at 0."""
        response = await client.get("/payments/wallet/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert float(data.get("balance", -1)) == 0

    async def test_get_wallet_unauthorized(self, client: AsyncClient):
        response = await client.get("/payments/wallet/")
        assert response.status_code == 401

    async def test_get_wallet_transactions_empty(self, client: AsyncClient, golfer_headers: dict):
        response = await client.get("/payments/wallet/transactions/", headers=golfer_headers)
        assert response.status_code == 200
        body = response.json()
        assert body.get("data") == []

    async def test_get_wallet_transactions_unauthorized(self, client: AsyncClient):
        response = await client.get("/payments/wallet/transactions/")
        assert response.status_code == 401

    @pytest.mark.paystack
    async def test_topup_wallet_returns_authorization_url(self, client: AsyncClient, verified_golfer_headers: dict):
        """Real Paystack transaction initialisation (needs a valid test key)."""
        response = await client.post(
            "/payments/wallet/topup/",
            json={"amount": 5000},
            headers=verified_golfer_headers,
        )
        # oguild's Ok() always answers 200 regardless of the route decorator's
        # declared status_code — same pattern as POST /rounds/ elsewhere in
        # this suite, so this matches actual (not decorator-declared) behavior.
        assert response.status_code == 200
        data = response.json()["data"]
        assert data.get("authorization_url")
        assert data.get("payment_reference")

    async def test_topup_wallet_stubbed_paystack(
        self, client: AsyncClient, verified_golfer_headers: dict, stub_paystack
    ):
        """Top-up initialises a Paystack transaction for the amount (in kobo)
        and hands back its checkout URL and our payment reference."""
        response = await client.post(
            "/payments/wallet/topup/",
            json={"amount": 5000},
            headers=verified_golfer_headers,
        )
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        assert data["authorization_url"].startswith("https://checkout.paystack.test/")
        assert data.get("payment_reference")
        inits = [p for _, endpoint, p in stub_paystack if endpoint == "/transaction/initialize"]
        assert len(inits) == 1
        assert inits[0]["amount"] == 500_000

    async def test_topup_wallet_requires_verified_email(self, client: AsyncClient, golfer_headers: dict):
        response = await client.post(
            "/payments/wallet/topup/", json={"amount": 5000}, headers=golfer_headers
        )
        assert response.status_code == 400
        assert response.json().get("code") == "EMAIL_REQUIRED"

    async def test_topup_wallet_missing_amount(self, client: AsyncClient, verified_golfer_headers: dict):
        response = await client.post("/payments/wallet/topup/", json={}, headers=verified_golfer_headers)
        assert response.status_code == 400
        assert response.json().get("code") != "EMAIL_REQUIRED"

    async def test_topup_wallet_unauthorized(self, client: AsyncClient):
        response = await client.post("/payments/wallet/topup/", json={"amount": 5000})
        assert response.status_code == 401

    async def test_topup_wallet_zero_amount_rejected(self, client: AsyncClient, verified_golfer_headers: dict, stub_paystack):
        """Paystack init should reject (or the manager should reject) a
        non-positive top-up amount rather than silently crediting nothing."""
        response = await client.post(
            "/payments/wallet/topup/",
            json={"amount": 0},
            headers=verified_golfer_headers,
        )
        assert response.status_code in (400, 422)
        assert response.json().get("code") != "EMAIL_REQUIRED"
        assert not [c for c in stub_paystack if c[1] == "/transaction/initialize"]


class TestWalletAdminCreditDebit:
    """Admin-manual wallet adjustments -- credit already existed; debit is
    its correction/clawback counterpart."""

    async def _get_golfer_account_id(self, client: AsyncClient, golfer_headers: dict) -> str:
        response = await client.get("/accounts/me/", headers=golfer_headers)
        assert response.status_code == 200
        return response.json()["data"]["id"]

    async def test_admin_credit_then_debit_reduces_balance(
        self, client: AsyncClient, golfer_headers: dict, admin_headers: dict
    ):
        account_id = await self._get_golfer_account_id(client, golfer_headers)

        credit_response = await client.post(
            "/payments/wallet/admin/credit/",
            json={"account_id": account_id, "amount": 5000, "caption": "Test credit"},
            headers=admin_headers,
        )
        assert credit_response.status_code == 200
        assert float(credit_response.json()["data"]["balance"]) == 5000

        debit_response = await client.post(
            "/payments/wallet/admin/debit/",
            json={"account_id": account_id, "amount": 2000, "caption": "Test correction"},
            headers=admin_headers,
        )
        assert debit_response.status_code == 200
        assert float(debit_response.json()["data"]["balance"]) == 3000

        balance_response = await client.get(
            f"/payments/wallet/admin/{account_id}/", headers=admin_headers
        )
        assert float(balance_response.json()["data"]["balance"]) == 3000

    async def test_admin_debit_rejects_overdraw(
        self, client: AsyncClient, golfer_headers: dict, admin_headers: dict
    ):
        account_id = await self._get_golfer_account_id(client, golfer_headers)

        response = await client.post(
            "/payments/wallet/admin/debit/",
            json={"account_id": account_id, "amount": 1_000_000, "caption": "Too much"},
            headers=admin_headers,
        )
        assert response.status_code == 400

    async def test_admin_debit_missing_amount(self, client: AsyncClient, admin_headers: dict):
        response = await client.post(
            "/payments/wallet/admin/debit/",
            json={"account_id": str(uuid.uuid4())},
            headers=admin_headers,
        )
        assert response.status_code == 400

    async def test_admin_debit_unauthorized(self, client: AsyncClient):
        response = await client.post(
            "/payments/wallet/admin/debit/",
            json={"account_id": str(uuid.uuid4()), "amount": 100},
        )
        assert response.status_code == 401

    async def test_admin_debit_forbidden_for_golfer(
        self, client: AsyncClient, golfer_headers: dict
    ):
        account_id = await self._get_golfer_account_id(client, golfer_headers)
        response = await client.post(
            "/payments/wallet/admin/debit/",
            json={"account_id": account_id, "amount": 100},
            headers=golfer_headers,
        )
        assert response.status_code == 403


class TestWalletBookingFlow:
    """Booking a tee time with `provider: "wallet"` — the golfer starts with
    an empty wallet, so this exercises the insufficient-balance error path,
    which must surface as a clean 400 (not a masked 500)."""

    async def _get_or_create_tee_time(self, client: AsyncClient, admin_headers: dict):
        list_response = await client.get("/tee_times/", headers=admin_headers)
        if list_response.status_code == 200:
            tee_times = list_response.json().get("data", [])
            if tee_times:
                return tee_times[0].get("id")

        from datetime import date, timedelta

        # Must be in the future: GET /tee_times/ defaults to start_date=today.
        start = date.today() + timedelta(days=7)
        generate_data = {
            "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=1)).isoformat(),
            "start_time": "08:00:00",
            "end_time": "12:00:00",
            "interval_minutes": 30,
            "member_base_price": 5000.0,
            "non_member_base_price": 8000.0,
        }
        gen_response = await client.post("/tee_times/generate/", json=generate_data, headers=admin_headers)
        if gen_response.status_code in (200, 201):
            list_response = await client.get("/tee_times/", headers=admin_headers)
            if list_response.status_code == 200:
                tee_times = list_response.json().get("data", [])
                if tee_times:
                    return tee_times[0].get("id")
        return None

    async def test_book_with_empty_wallet_fails_cleanly(
        self, client: AsyncClient, verified_golfer_headers: dict, admin_headers: dict
    ):
        golfer_headers = verified_golfer_headers
        tee_time_id = await self._get_or_create_tee_time(client, admin_headers)
        if not tee_time_id:
            pytest.skip("Could not obtain a tee time to book")

        response = await client.post(
            f"/tee_times/{tee_time_id}/book/",
            json={"player_count": 1, "provider": "wallet"},
            headers=golfer_headers,
        )
        # Must be a clean, actionable error — never a masked 500 — and must
        # not silently succeed with an unfunded wallet.
        assert response.status_code in (400, 402, 409)
        body = response.json()
        assert "insufficient" in (body.get("message") or "").lower() or "wallet" in (
            body.get("message") or ""
        ).lower()

    async def test_wallet_balance_unaffected_by_failed_booking(
        self, client: AsyncClient, verified_golfer_headers: dict, admin_headers: dict
    ):
        """A failed wallet debit must never leave the wallet balance negative
        or partially decremented."""
        golfer_headers = verified_golfer_headers
        tee_time_id = await self._get_or_create_tee_time(client, admin_headers)
        if not tee_time_id:
            pytest.skip("Could not obtain a tee time to book")

        await client.post(
            f"/tee_times/{tee_time_id}/book/",
            json={"player_count": 1, "provider": "wallet"},
            headers=golfer_headers,
        )
        wallet_response = await client.get("/payments/wallet/", headers=golfer_headers)
        assert wallet_response.status_code == 200
        assert float(wallet_response.json()["data"].get("balance", -1)) >= 0
