from decimal import Decimal
from datetime import date
from typing import Literal, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import RedirectResponse
from oguild.response import Error, Ok
from src.utils.response import OkList

from src import Database, get_db
from src.core.auth import Auth
from src.core.middleware import get_current_user
from src.modules.payment.manager import PaymentAccountManager
from src.modules.payment.wallet_overview import DEFAULT_SORT as DEFAULT_WALLET_SORT
from src.modules.payment.wallet_overview import WalletOverview
from src.services.payment import Payment, PaystackService, is_payment_successful
from src.services.settings_service import settings_service
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

payment = APIRouter()


def _parse_amount(raw: Any) -> float:
    """A positive money amount, or a clean 400 -- never a 500 from float()."""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise Error("amount must be a number", 400)
    if value <= 0:
        raise Error("amount must be greater than zero", 400)
    return value
auth = Auth()


def _payment_owner_ids(row: Dict[str, Any]) -> set:
    metadata = row.get("metadata") or {}
    if isinstance(metadata, str):
        import json as _json

        try:
            metadata = _json.loads(metadata)
        except Exception:
            metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    return {
        str(v)
        for v in (metadata.get("account_id"), row.get("created_by"))
        if v
    }


async def _require_payment_owner_or_staff(
    db: Database,
    current_user: Dict[str, Any],
    *,
    payment_id: Optional[str] = None,
    reference: Optional[str] = None,
) -> None:
    """Golfers may only see/verify their own payments (metadata.account_id
    or created_by); admin/staff/starter may see any. Unknown payments fall
    through so the handler returns its normal 404."""
    if auth.is_admin_staff_or_starter(current_user or {}):
        return
    if payment_id is not None:
        rows = await db.select(
            "SELECT id, metadata, created_by FROM payments WHERE id::text = $1",
            (str(payment_id),),
        )
    else:
        rows = await db.select(
            "SELECT id, metadata, created_by FROM payments WHERE reference = $1",
            (str(reference),),
        )
    if not rows:
        return
    sub = str((current_user or {}).get("sub") or "")
    if not sub or sub not in _payment_owner_ids(dict(rows[0])):
        raise Error("You do not have access to this payment", 403)


@payment.get("/")
async def list_payments(
    status: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: Optional[str] = Query(default=None, max_length=100),
    start: Optional[date] = Query(default=None),
    end: Optional[date] = Query(default=None),
    type: Optional[str] = Query(default=None, max_length=40),
    channel: Optional[str] = Query(default=None, max_length=20),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    List every payment (Admin/Staff only), optionally filtered by status, club
    days (start/end), payment type, channel and search, newest first -- the
    admin Payments page.
    """
    require_access(current_user, 'payments', VIEW)
    payment_manager = Payment(db)
    result = await payment_manager.list_payments(status, page, page_size, search, start, end, type, channel)
    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@payment.get("/deeplink/resolve/")
async def resolve_payment_deeplink(
    reference: Optional[str] = Query(default=None),
    trxref: Optional[str] = Query(default=None),
    flow: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Database = Depends(get_db),
):
    """
    Helper endpoint for Paystack redirect callbacks.
    Resolves payment reference to an app deep link and redirects to it.
    """
    payment_manager = Payment(db)
    payment_reference = reference or trxref
    if not payment_reference:
        from oguild.response import Error

        raise Error("payment reference is required", 400)

    target = await payment_manager.resolve_deeplink_target(
        payment_reference=payment_reference,
        flow=flow,
        status=status,
    )
    return RedirectResponse(url=target, status_code=302)


@payment.get("/banks/")
async def get_banks(
    country: str = Query(default="nigeria", description="Country code"),
    use_cursor: bool = Query(
        default=False, description="Use cursor-based pagination"
    ),
    search: Optional[str] = Query(
        default=None, description="Search banks by name"
    ),
):
    """
    Get list of banks from Paystack.
    """
    paystack_service = PaystackService()
    banks = await paystack_service.get_banks(
        country=country, use_cursor=use_cursor, search=search
    )

    return OkList(data=serialize_response(banks))


@payment.get("/accounts/statements/")
async def get_account_statements(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get financial statements for payment accounts with revenue, income breakdowns,
    and time-based summaries (monthly, quarterly, yearly) (Admin/Staff only).
    Defaults to current month if dates not provided.
    """
    require_access(current_user, ['payments', 'payment_setup'], VIEW)

    import calendar
    from datetime import datetime

    manager = PaymentAccountManager(db)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    filters = {}
    period_type = query_params.get("period", "monthly")
    if period_type:
        period_type = period_type.lower()
    else:
        period_type = "monthly"
    filters["period"] = period_type

    start_date = query_params.get("start_date")
    end_date = query_params.get("end_date")

    if not start_date or not end_date:
        now = datetime.now()
        start_dt = None
        end_dt = None

        if period_type == "monthly":
            start_dt = now.replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            )
            last_day = calendar.monthrange(now.year, now.month)[1]
            end_dt = now.replace(
                day=last_day, hour=23, minute=59, second=59, microsecond=999999
            )
        elif period_type == "quarterly":
            quarter_start_month = ((now.month - 1) // 3) * 3 + 1
            start_dt = now.replace(
                month=quarter_start_month,
                day=1,
                hour=0,
                minute=0,
                second=0,
                microsecond=0,
            )
            quarter_end_month = quarter_start_month + 2
            last_day = calendar.monthrange(now.year, quarter_end_month)[1]
            end_dt = now.replace(
                month=quarter_end_month,
                day=last_day,
                hour=23,
                minute=59,
                second=59,
                microsecond=999999,
            )
        elif period_type == "yearly":
            start_dt = now.replace(
                month=1, day=1, hour=0, minute=0, second=0, microsecond=0
            )
            end_dt = now.replace(
                month=12,
                day=31,
                hour=23,
                minute=59,
                second=59,
                microsecond=999999,
            )
        else:
            start_dt = now.replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            )
            last_day = calendar.monthrange(now.year, now.month)[1]
            end_dt = now.replace(
                day=last_day, hour=23, minute=59, second=59, microsecond=999999
            )

        if not start_date:
            start_date = start_dt
        if not end_date:
            end_date = end_dt

    if start_date:
        if isinstance(start_date, str):
            try:
                start_date = datetime.fromisoformat(
                    start_date.replace("Z", "+00:00")
                )
            except ValueError:
                start_date = datetime.fromisoformat(start_date)
        filters["start_date"] = start_date

    if end_date:
        if isinstance(end_date, str):
            try:
                end_date = datetime.fromisoformat(
                    end_date.replace("Z", "+00:00")
                )
            except ValueError:
                end_date = datetime.fromisoformat(end_date)
        filters["end_date"] = end_date

    if query_params.get("account_id"):
        filters["account_id"] = query_params.get("account_id")
    if query_params.get("payment_type_id"):
        filters["payment_type_id"] = query_params.get("payment_type_id")

    result = await manager.get_account_statements(filters)
    return Ok(data=serialize_response(result))


@payment.post("/verify/{payment_reference}/")
async def verify_payment(
    payment_reference: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Verify a payment. Owner (payment.metadata.account_id / created_by) or staff.
    """
    payment_manager = Payment(db)
    await _require_payment_owner_or_staff(
        db,
        current_user,
        reference=payment_manager._normalize_scanned_payment_reference(
            payment_reference
        ),
    )
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}

    result = await payment_manager.verify_payment(
        payment_reference,
        provider=payload.get("provider", "paystack"),
        receipt_data=payload.get("receipt_data"),
        expected_bundle_id=payload.get("expected_bundle_id"),
        expected_product_id=payload.get("expected_product_id"),
    )

    # A verified wallet_topup payment credits the wallet here rather than in
    # verify_payment() itself, to keep that shared, heavily-used method free
    # of wallet-specific branching. confirm_wallet_topup is idempotent.
    metadata = result.get("metadata") or {}
    if isinstance(metadata, str):
        import json as _json

        try:
            metadata = _json.loads(metadata)
        except Exception:
            metadata = {}
    if is_payment_successful(result.get("status")) and metadata.get("purpose") == "wallet_topup":
        await payment_manager.confirm_wallet_topup(result["id"])

    return Ok(data=serialize_response(result))


@payment.get("/wallet/")
async def get_wallet(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get the current user's wallet balance. Auto-creates an (empty) wallet on
    first access — every golfer effectively already "has" a wallet.
    """
    payment_manager = Payment(db)
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)

    result = await payment_manager.get_wallet_balance(account_id)
    return Ok(data=serialize_response(result))


@payment.get("/wallet/transactions/")
async def get_wallet_transactions(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get the current user's wallet transaction history (top-ups, debits,
    refunds), newest first.
    """
    payment_manager = Payment(db)
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)

    result = await payment_manager.list_wallet_transactions(account_id, page, page_size)
    return OkList(data=serialize_response(result.get("data", [])), meta=serialize_response(result.get("meta", {})))


@payment.post("/wallet/topup/", status_code=status.HTTP_201_CREATED)
async def topup_wallet(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Start funding the current user's wallet. Returns a Paystack
    authorization_url exactly like a tee-time booking payment does — the app
    opens it, then calls the normal POST /payments/verify/{reference}/ to
    confirm, which credits the wallet on success.
    """
    payment_manager = Payment(db)
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)

    payload = serialize_request(await request.json())
    amount = payload.get("amount")
    if amount is None:
        raise Error("amount is required", 400)

    result = await payment_manager.initiate_wallet_topup(account_id, _parse_amount(amount))
    return Ok(data=serialize_response(result))


@payment.get("/account/{account_id}/")
async def get_account_payments(
    account_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    List every payment tied to an account -- green fees, tee times,
    membership, wallet top-ups (Admin/Staff only), newest first. Powers the
    "payment history" section of the account-detail view.
    """
    require_access(current_user, ['payments', 'accounts'], VIEW)
    payment_manager = Payment(db)
    result = await payment_manager.list_account_payments(account_id, page, page_size)
    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


# Declared before /wallet/admin/{account_id}/ so "summary" and "accounts"
# aren't captured as an account id.
@payment.get("/wallet/admin/summary/")
async def get_admin_wallet_summary(
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Club-wide wallet stats (Admin/Staff only): cash held, funded wallets,
    top-ups split Paystack vs manual, wallet spend, and the top 10 holders.
    """
    require_access(current_user, ['wallet', 'dashboard'], VIEW)
    result = await WalletOverview(db).summary()
    return Ok(data=result)


@payment.get("/wallet/admin/accounts/")
async def list_admin_wallet_accounts(
    q: Optional[str] = Query(default=None),
    sort: str = Query(default=DEFAULT_WALLET_SORT),
    funded_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Every member's wallet (Admin/Staff only), searchable by name, email,
    phone, TYBID or membership number. `totals` covers the whole filtered
    set, not just the returned page.
    """
    require_access(current_user, 'wallet', VIEW)
    result = await WalletOverview(db).list_accounts(
        q=q, sort=sort, funded_only=funded_only, page=page, page_size=page_size
    )
    return OkList(data=result["data"], meta=result["meta"], totals=result["totals"])


@payment.get("/wallet/admin/{account_id}/")
async def get_admin_wallet(
    account_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get any account's wallet balance (Admin/Staff only). Auto-creates an
    empty wallet on first access, matching the golfer-side endpoint.
    """
    require_access(current_user, ['wallet', 'accounts'], VIEW)
    payment_manager = Payment(db)
    result = await payment_manager.get_wallet_balance(account_id)
    return Ok(data=serialize_response(result))


@payment.get("/wallet/admin/{account_id}/transactions/")
async def get_admin_wallet_transactions(
    account_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    movement: Literal["all", "topup", "payment", "refund", "staff_credit", "staff_debit"] = "all",
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get any account's wallet transaction history (Admin/Staff only), newest
    first.
    """
    require_access(current_user, ['wallet', 'accounts'], VIEW)
    payment_manager = Payment(db)
    result = await payment_manager.list_wallet_transactions(account_id, page, page_size, movement=movement)
    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@payment.post("/wallet/admin/credit/", status_code=status.HTTP_201_CREATED)
async def credit_wallet_admin(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Credit a golfer's wallet manually (Admin/Staff only). Records a completed
    wallet_topup payment plus a wallet transaction carrying the admin's
    caption, and returns the updated balance with the payment reference for
    the receipt.
    """
    require_access(current_user, 'wallet', MANAGE)
    payment_manager = Payment(db)
    payload = serialize_request(await request.json())
    account_id = payload.get("account_id")
    amount = payload.get("amount")
    caption = payload.get("caption") or payload.get("notes")
    if not account_id:
        raise Error("account_id is required", 400)
    if amount is None:
        raise Error("amount is required", 400)

    result = await payment_manager.admin_credit_wallet(
        account_id=account_id,
        amount=_parse_amount(amount),
        caption=caption,
        created_by=current_user.get("sub"),
    )
    return Ok(data=serialize_response(result))


@payment.post("/wallet/admin/debit/", status_code=status.HTTP_201_CREATED)
async def debit_wallet_admin(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Debit a golfer's wallet manually (Admin/Staff only) -- for correcting a
    mistaken credit or clawing back a balance. Records a wallet transaction
    carrying the admin's caption and returns the updated balance. Fails with
    400 if it would take the wallet negative.
    """
    require_access(current_user, 'wallet', MANAGE)
    payment_manager = Payment(db)
    payload = serialize_request(await request.json())
    account_id = payload.get("account_id")
    amount = payload.get("amount")
    caption = payload.get("caption") or payload.get("notes")
    if not account_id:
        raise Error("account_id is required", 400)
    if amount is None:
        raise Error("amount is required", 400)

    result = await payment_manager.admin_debit_wallet(
        account_id=account_id,
        amount=_parse_amount(amount),
        caption=caption,
        created_by=current_user.get("sub"),
    )
    return Ok(data=serialize_response(result))


@payment.get("/{payment_id}/status/")
async def get_payment_status(
    payment_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get payment status and details by payment ID (owner or staff).
    """
    await _require_payment_owner_or_staff(db, current_user, payment_id=payment_id)
    payment_manager = Payment(db)

    result = await payment_manager.get_payment_status(payment_id)

    return Ok(data=serialize_response(result))


@payment.get("/reference/{reference}/status/")
async def get_payment_status_by_reference(
    reference: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get payment status and details by payment reference (owner or staff).
    """
    await _require_payment_owner_or_staff(db, current_user, reference=reference)
    payment_manager = Payment(db)

    result = await payment_manager.get_payment_status_by_reference(reference)

    return Ok(data=serialize_response(result))


@payment.post("/webhook/")
async def payment_webhook(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Handle Paystack payment webhooks.
    """
    payment_manager = Payment(db)
    paystack_service = PaystackService()

    raw_payload = await request.body()
    payload = serialize_request(await request.json())
    event_type = payload.get("event")
    data = payload.get("data", {})
    signature = (
        request.headers.get("x-paystack-signature")
        or request.headers.get("X-Paystack-Signature")
    )

    if not paystack_service.verify_webhook_signature(raw_payload, signature):
        from oguild.response import Error
        raise Error("Invalid webhook signature", 401)

    if not event_type:
        return Ok("Event type is required")

    success = await payment_manager.process_webhook(event_type, data)

    return Ok(data={"processed": success})


@payment.post("/apple/notifications/")
async def apple_notifications_webhook(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Handle App Store Server Notifications v2.
    """
    payment_manager = Payment(db)
    payload = serialize_request(await request.json())
    signed_payload = payload.get("signed_payload") or payload.get("signedPayload")
    result = await payment_manager.process_apple_notification(signed_payload)
    return Ok(data=serialize_response(result))


@payment.post("/{payment_id}/refund/")
async def refund_payment(
    payment_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Process a payment refund. (Admin/Staff only.)
    """
    require_access(current_user, 'payments', MANAGE)

    payment_manager = Payment(db)

    payload = serialize_request(await request.json())
    amount = payload.get("amount")
    reason = payload.get("reason")

    result = await payment_manager.refund_payment(
        payment_id=payment_id, amount=amount, reason=reason
    )

    return Ok(data=serialize_response(result))


@payment.post("/manual/", status_code=201)
async def create_manual_payment(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Create a manual payment (Admin only).
    Used for recording payments like donations, cash payments, etc.
    """
    require_access(current_user, 'payments', MANAGE)

    payload = serialize_request(await request.json())
    payment_manager = Payment(db)

    result = await payment_manager.create_manual_payment(
        amount=payload.get("amount"),
        payment_type_id=payload.get("payment_type_id"),
        currency=payload.get("currency", "NGN"),
        method=payload.get("method", "cash"),
        account_id=payload.get("account_id"),
        metadata=payload.get("metadata"),
        notes=payload.get("notes"),
        account_allocations=payload.get("account_allocations"),
        created_by=current_user.get("sub"),
    )

    # Send admin notification for manual payment
    try:
        from src.services.notification import notification_service
        account_email = payload.get("metadata", {}).get("email") or current_user.get("email")
        account_name = (current_user.get("first_name", "") + " " + current_user.get("last_name", "")).strip() or "Admin"
        await notification_service._send_admin_payment_notification(
            notification_type="payment_confirmed",
            template_variables={
                "subject": "Manual Payment Created",
                "payment_amount": str(payload.get("amount", "")),
                "payment_reference": result.get("payment_reference", ""),
                "payment_status": "completed",
            },
            user_email=account_email,
            user_name=account_name,
        )
    except Exception as e:
        from src import logger
        logger.error(f"Failed to send admin notification for manual payment: {e}")

    return Ok(
        message="Manual payment created successfully",
        data=serialize_response(result),
    )


@payment.post("/manual-linked/", status_code=201)
async def create_linked_manual_payment(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Create a manual payment and immediately bind it to a booking/participant/membership target.
    """
    require_access(current_user, ['payments', 'starter'], MANAGE, allow=('starter',))

    payload = serialize_request(await request.json())
    payment_manager = Payment(db)

    result = await payment_manager.create_manual_payment_entry(
        payment_for=payload.get("payment_for"),
        target_type=payload.get("target_type"),
        target_id=payload.get("target_id"),
        amount=payload.get("amount"),
        currency=payload.get("currency", "NGN"),
        method=payload.get("method", "cash"),
        notes=payload.get("notes"),
        metadata=payload.get("metadata"),
        account_allocations=payload.get("account_allocations"),
        created_by=current_user.get("sub"),
        account_id=payload.get("account_id"),
        tybid=payload.get("tybid"),
        tee_time_id=payload.get("tee_time_id"),
        players_count=payload.get("players_count"),
        special_requests=payload.get("special_requests"),
        auto_check_in=bool(
            payload.get("auto_check_in", payload.get("autoCheckIn", False))
        ),
        check_in_notes=payload.get("check_in_notes")
        or payload.get("checkInNotes"),
        first_name=payload.get("first_name"),
        last_name=payload.get("last_name"),
        phone_number=payload.get("phone_number"),
        email=payload.get("email"),
        membership_plan_id=payload.get("membership_plan_id"),
        auto_renewal=bool(payload.get("auto_renewal", False)),
        tournament_id=payload.get("tournament_id"),
        registration_role=payload.get("registration_role", "player"),
        registration_roles=payload.get("registration_roles")
        or payload.get("registrationRoles"),
        round_id=payload.get("round_id"),
    )

    return Ok(
        message="Linked manual payment created successfully",
        data=serialize_response(result),
    )


@payment.get("/green-fee-overrides/")
async def get_green_fee_overrides(
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    List account-specific green fee overrides.
    """
    require_access(current_user, ['payment_setup', 'accounts'], VIEW)
    payment_settings = await settings_service.get_payment_settings()
    overrides = payment_settings.get("green_fee_account_overrides", {})
    if not isinstance(overrides, dict):
        overrides = {}
    return OkList(data=serialize_response(overrides))


@payment.put("/green-fee-overrides/{account_id}/")
async def set_green_fee_override(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Set or update a green fee override for a specific account.
    """
    # Per-golfer prices are an admin decision (staff can read them).
    require_access(current_user, 'payment_setup', MANAGE)
    payload = serialize_request(await request.json())
    amount = payload.get("amount")
    if amount is None:
        amount = payload.get("green_fee_amount")
    if amount is None:
        raise Error("amount is required", 400)

    await settings_service.set_payment_green_fee_override(account_id, amount)
    return Ok(
        message="Green fee override saved successfully",
        data=serialize_response(
            {
                "account_id": account_id,
                "green_fee_amount": float(amount),
            }
        ),
    )


@payment.delete("/green-fee-overrides/{account_id}/")
async def delete_green_fee_override(
    account_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Remove a green fee override for a specific account.
    """
    # Per-golfer prices are an admin decision (staff can read them).
    require_access(current_user, 'payment_setup', MANAGE)
    await settings_service.set_payment_green_fee_override(account_id, None)
    return Ok(
        message="Green fee override removed successfully",
        data=serialize_response({"account_id": account_id}),
    )


@payment.get("/tee-time-overrides/")
async def get_tee_time_overrides(
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    List account-specific tee time payment overrides.
    """
    require_access(current_user, ['payment_setup', 'accounts'], VIEW)
    payment_settings = await settings_service.get_payment_settings()
    overrides = payment_settings.get("tee_time_account_overrides", {})
    if not isinstance(overrides, dict):
        overrides = {}
    return OkList(data=serialize_response(overrides))


@payment.put("/tee-time-overrides/{account_id}/")
async def set_tee_time_override(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Set or update a tee time price override for a specific account. It is a
    per-seat price: it replaces the member/non-member price for that
    golfer's own seat only (whoever books it), not the booking total.
    Admin only.
    """
    # Per-golfer prices are an admin decision (staff can read them).
    require_access(current_user, 'payment_setup', MANAGE)
    payload = serialize_request(await request.json())
    amount = payload.get("amount")
    if amount is None:
        amount = payload.get("tee_time_amount")
    if amount is None:
        amount = payload.get("total_amount")
    if amount is None:
        raise Error("amount is required", 400)

    await settings_service.set_payment_tee_time_override(account_id, amount)
    return Ok(
        message="Tee time override saved successfully",
        data=serialize_response(
            {
                "account_id": account_id,
                "tee_time_amount": float(amount),
            }
        ),
    )


@payment.delete("/tee-time-overrides/{account_id}/")
async def delete_tee_time_override(
    account_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Remove a tee time payment override for a specific account.
    """
    # Per-golfer prices are an admin decision (staff can read them).
    require_access(current_user, 'payment_setup', MANAGE)
    await settings_service.set_payment_tee_time_override(account_id, None)
    return Ok(
        message="Tee time override removed successfully",
        data=serialize_response({"account_id": account_id}),
    )


@payment.post("/accounts/", status_code=201)
async def create_payment_account(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Create a new payment account (Admin only).
    """
    require_access(current_user, 'payment_setup', MANAGE)

    payload = serialize_request(await request.json())
    manager = PaymentAccountManager(db)

    result = await manager.create_payment_account(
        payload, created_by=current_user.get("sub")
    )

    return Ok(
        message="Payment account created successfully",
        data=serialize_response(result),
    )


@payment.get("/accounts/")
async def get_payment_accounts(
    request: Request,
    is_active: Optional[bool] = Query(
        None, description="Filter by active status"
    ),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get all payment accounts with optional filtering (Admin/Staff only).
    """
    require_access(current_user, ['payment_setup', 'payments'], VIEW)
    manager = PaymentAccountManager(db)
    filters = {}

    if is_active is not None:
        filters["is_active"] = is_active

    result = await manager.get_payment_accounts(filters)
    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=result.get("meta", {}),
    )


@payment.get("/accounts/{account_id}/")
async def get_payment_account(
    account_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get a single payment account by ID (Admin/Staff only).
    """
    require_access(current_user, ['payment_setup', 'payments'], VIEW)
    manager = PaymentAccountManager(db)
    result = await manager.get_payment_account(account_id)
    return Ok(data=serialize_response(result))


@payment.put("/accounts/{account_id}/")
async def update_payment_account(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Update a payment account (Admin only).
    """
    require_access(current_user, 'payment_setup', MANAGE)

    payload = serialize_request(await request.json())
    manager = PaymentAccountManager(db)

    result = await manager.update_payment_account(account_id, payload)
    return Ok(
        message="Payment account updated successfully",
        data=serialize_response(result),
    )


@payment.delete("/accounts/{account_id}/")
async def delete_payment_account(
    account_id: str,
    force: bool = Query(
        False, description="Force delete even if allocations exist"
    ),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Delete a payment account (Admin only).
    """
    require_access(current_user, 'payment_setup', MANAGE)

    manager = PaymentAccountManager(db)
    result = await manager.delete_payment_account(account_id, force=force)
    return Ok(
        message="Payment account deleted successfully",
        data=serialize_response(result),
    )


@payment.get("/accounts/{account_id}/summary/")
async def get_account_summary(
    account_id: str,
    start_date: Optional[str] = Query(None, description="Start date filter"),
    end_date: Optional[str] = Query(None, description="End date filter"),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get summary statistics for a payment account (Admin/Staff only).
    """
    require_access(current_user, ['payment_setup', 'payments'], VIEW)
    manager = PaymentAccountManager(db)
    filters = {}
    if start_date:
        filters["start_date"] = start_date
    if end_date:
        filters["end_date"] = end_date

    result = await manager.get_account_summary(account_id, filters)
    return Ok(data=serialize_response(result))


@payment.post("/accounts/{account_id}/sync-paystack/")
async def sync_paystack_subaccount(
    account_id: str,
    force: bool = Query(
        True, description="Force sync even if subaccount exists"
    ),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Sync/create Paystack subaccount for a payment account (Admin/Staff only).
    """
    require_access(current_user, 'payment_setup', MANAGE)

    manager = PaymentAccountManager(db)
    result = await manager.sync_paystack_subaccount(account_id, force=force)

    return Ok(
        message=result.get("message", "Subaccount synced successfully"),
        data=serialize_response(result),
    )


@payment.post("/{payment_id}/allocate/")
async def allocate_payment(
    payment_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Allocate a payment to one or more payment accounts with split ratios (Admin only).

    Request body:
    {
        "allocations": [
            {
                "payment_account_id": "uuid",
                "allocation_percentage": 50.0,
                "is_primary": true,
                "notes": "Optional notes"
            },
            {
                "payment_account_id": "uuid",
                "allocation_percentage": 50.0,
                "is_primary": false
            }
        ]
    }

    Total allocation_percentage must equal 100%.
    """
    require_access(current_user, 'payments', MANAGE)

    payload = serialize_request(await request.json())
    allocations = payload.get("allocations", [])

    if not allocations:
        from oguild.response import Error

        raise Error("At least one allocation is required", 400)

    manager = PaymentAccountManager(db)
    result = await manager.allocate_payment_to_accounts(
        payment_id, allocations
    )

    return Ok(
        message="Payment allocated successfully",
        data=serialize_response(result),
    )


@payment.get("/{payment_id}/allocations/")
async def get_payment_allocations(
    payment_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get all allocations for a payment (Admin/Staff only).
    """
    require_access(current_user, 'payments', VIEW)
    manager = PaymentAccountManager(db)
    result = await manager.get_payment_allocations(payment_id)
    return Ok(data=serialize_response(result))


@payment.get("/split-rules/")
async def get_split_rules(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Get split rules for payment types (Admin/Staff only).
    """
    require_access(current_user, ['payment_setup', 'payments'], VIEW)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    payment_type_id = query_params.get("payment_type_id")
    is_active = query_params.get("is_active")
    group_by = query_params.get("group_by")

    if is_active is not None:
        if isinstance(is_active, str):
            is_active = is_active.lower() in ("true", "1", "yes", "on")
        else:
            is_active = bool(is_active)

    manager = PaymentAccountManager(db)
    result = await manager.get_split_rules(
        payment_type_id=payment_type_id,
        is_active=is_active,
        group_by=group_by,
    )

    return Ok(data=serialize_response(result))


@payment.post("/split-rules/", status_code=201)
async def create_or_update_split_rules(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Create or update split rules for a payment type (Admin/Staff only).
    """
    require_access(current_user, 'payment_setup', MANAGE)

    payload = serialize_request(await request.json())
    manager = PaymentAccountManager(db)

    result = await manager.create_or_update_split_rules(payload)

    return Ok(
        message=result.get("message", "Split rules processed successfully"),
        data=serialize_response(result),
    )


@payment.put("/split-rules/{rule_id}/")
async def update_split_rule(
    rule_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Update a single split rule by ID (Admin/Staff only).
    """
    require_access(current_user, 'payment_setup', MANAGE)

    payload = serialize_request(await request.json())
    manager = PaymentAccountManager(db)

    result = await manager.update_split_rule(rule_id, payload)

    return Ok(
        message="Split rule updated successfully",
        data=serialize_response(result),
    )


@payment.delete("/split-rules/{rule_id}/")
async def delete_split_rule(
    rule_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Delete a single split rule by ID (Admin/Staff only).
    """
    require_access(current_user, 'payment_setup', MANAGE)

    manager = PaymentAccountManager(db)
    result = await manager.delete_split_rule(rule_id)

    return Ok(
        message="Split rule deleted successfully",
        data=serialize_response(result),
    )
