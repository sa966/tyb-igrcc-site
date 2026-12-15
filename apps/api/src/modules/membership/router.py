from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import (APIRouter, Depends, File, Form, Query, Request, Response,
                     UploadFile, status)
from oguild.response import Error, Ok

from src import Database, get_db, logger
from src.core.optional_auth import signed_in_account_id
from src.core.auth import auth
from src.core.middleware import get_current_user
from src.services.media import media_service
from src.services.payment import Payment
from src.utils.sanitizer import parse_csv_string
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, has_access, require_access, require_admin

from .manager import MembershipManager
from .util import (clamp_page, clamp_page_size, scrub_public_pii,
                   to_directory_entry)

membership = APIRouter()


@membership.get("/form/")
async def get_membership_form(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Download the membership application form PDF from storage/membership bucket.
    """
    from decouple import config
    from fastapi.responses import RedirectResponse

    form_file_name = config(
        "MEMBERSHIP_FORM_FILE_NAME", default="membership_application_form.pdf"
    )

    try:
        media_service.ensure_bucket_exists("membership")

        download_url = media_service.get_object_url(
            form_file_name, bucket_name="membership"
        )

        return RedirectResponse(url=download_url, status_code=302)
    except Error as e:
        # Re-raise Error responses as-is (they already have proper status codes)
        logger.error(
            f"Failed to retrieve membership form '{form_file_name}': {e}"
        )
        raise
    except Exception as e:
        logger.error(
            f"Failed to retrieve membership form '{form_file_name}': {e}"
        )
        raise Error(
            f"Membership form '{form_file_name}' not found in storage. "
            "Please ensure the file has been uploaded to the membership bucket.",
            404,
        )


@membership.post("/form/upload/", status_code=status.HTTP_201_CREATED)
async def upload_membership_form(
    request: Request,
    file: UploadFile = File(...),
    db: Database = Depends(get_db),
):
    """
    Upload a filled membership application form.
    """
    membership_manager = MembershipManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = serialize_request(dict(request.query_params))
    account_id = query_params.get("account_id") or current_user.get("sub")
    if (
        account_id
        and account_id != current_user.get("sub")
        and not has_access(current_user, "memberships", MANAGE)
    ):
        raise Error("Forbidden", 403)

    if not account_id:
        raise Error("Account ID is required", 400)

    if not file.filename.lower().endswith(".pdf"):
        raise Error("Only PDF files are allowed", 400)

    result = await membership_manager.service.upload_membership_form(
        account_id=account_id,
        file=file,
        original_name=file.filename,
    )

    return Ok(
        message=result.pop("message", "Membership form uploaded successfully"),
        data=serialize_response(result),
    )


@membership.post("/subscribe/", status_code=status.HTTP_201_CREATED)
async def subscribe_to_membership(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Subscribe to a membership plan with payment processing.
    """
    membership_manager = MembershipManager(db)
    current_user = serialize_request(current_user)

    payload = serialize_request(await request.json())
    requested_account_id = payload.get("account_id")
    if (
        requested_account_id
        and requested_account_id != current_user.get("sub")
        and not has_access(current_user, "memberships", MANAGE)
    ):
        raise Error("Forbidden", 403)
    account_id = requested_account_id or current_user.get("sub")
    payload["account_id"] = account_id

    result = await membership_manager.service.subscribe_to_membership(payload)

    return Ok(
        message="Membership subscription created. Please complete payment to activate.",
        data=serialize_response(result),
    )


@membership.get("/members/search/")
async def search_members(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Minimal member lookup for the 'pay for another member' picker (name +
    membership number only). Any signed-in member may call it."""
    membership_manager = MembershipManager(db)
    current_user = serialize_request(current_user)
    if not current_user.get("sub"):
        raise Error("Sign in to search members", 401)
    from src.core import rate_limit

    # A member list shouldn't be walkable: cap lookups per account.
    if rate_limit.ENABLED and not await rate_limit.hit(
        f"member-search:{current_user['sub']}", 30, 60
    ):
        raise rate_limit.too_many_requests(60)
    params = serialize_request(dict(request.query_params))
    query = params.get("q") or params.get("query") or ""
    result = await membership_manager.service.search_members(str(query))
    return Ok(data=serialize_response(result))


@membership.get("/pay-for-member/options/")
async def pay_for_member_options(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Which years another member can be paid for: their outstanding years when
    there are any, otherwise the current year."""
    membership_manager = MembershipManager(db)
    current_user = serialize_request(current_user)
    if not current_user.get("sub"):
        raise Error("Sign in to pay for a member", 401)
    params = serialize_request(dict(request.query_params))
    member_id = params.get("member_id") or params.get("account_id")
    if not member_id:
        raise Error("member_id is required", 400)
    result = await membership_manager.service.get_member_outstanding(str(member_id))
    return Ok(data=serialize_response(result))


@membership.post("/pay-for-member/", status_code=status.HTTP_201_CREATED)
async def pay_for_member(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """A member pays another member's annual subscription for the chosen year(s)
    (Paystack only, charged at the beneficiary's current plan annual fee per year)."""
    membership_manager = MembershipManager(db)
    current_user = serialize_request(current_user)
    payer_id = current_user.get("sub")
    if not payer_id:
        raise Error("Sign in to pay for a member", 401)
    payload = serialize_request(await request.json())
    payload["payer_account_id"] = payer_id
    result = await membership_manager.service.pay_for_member(payload)
    return Ok(
        message="Payment started. Complete it to cover the member's subscription.",
        data=serialize_response(result),
    )


@membership.post("/accounts/{account_id}/subscription-checkout/", status_code=status.HTTP_201_CREATED)
async def start_staff_subscription_checkout(
    account_id: UUID,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    require_access(current_user, "memberships", MANAGE)
    payload = serialize_request(await request.json())
    try:
        checkout_key = str(UUID(str(payload.get("checkout_key"))))
    except (ValueError, TypeError):
        raise Error("A valid checkout key is required", 400) from None
    payer_id = str(current_user["sub"])

    async with db.transaction():
        account = await db.select("SELECT id FROM accounts WHERE id = $1 FOR UPDATE", (account_id,))
        if not account:
            raise Error("Member not found", 404)
        existing = await db.select(
            """
            SELECT reference AS payment_reference, authorization_url, amount AS total_amount,
                   ARRAY(SELECT jsonb_array_elements_text(metadata->'years')::int) AS years
            FROM payments
            WHERE metadata->>'beneficiary_account_id' = $1
              AND metadata->>'payer_account_id' = $2
              AND metadata->>'staff_checkout_key' = $3
            """,
            (str(account_id), payer_id, checkout_key),
        )
        if existing:
            return Ok(data=serialize_response(dict(existing[0])))

        checkout = await MembershipManager(db).service.pay_for_member(
            {
                "payer_account_id": payer_id,
                "beneficiary_account_id": str(account_id),
                "years": payload.get("years"),
            },
            staff_checkout_key=checkout_key,
        )

    return Ok(data=serialize_response({
        key: checkout[key]
        for key in ("payment_reference", "authorization_url", "total_amount", "years")
    }))


@membership.post("/accounts/{account_id}/subscription-checkout/verify/")
async def verify_staff_subscription_checkout(
    account_id: UUID,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    require_access(current_user, "memberships", MANAGE)
    payload = serialize_request(await request.json())
    reference = str(payload.get("payment_reference") or "").strip()
    payments = await db.select(
        """
        SELECT reference
        FROM payments
        WHERE reference = $1
          AND metadata->>'beneficiary_account_id' = $2
          AND metadata->>'staff_checkout_key' IS NOT NULL
        """,
        (reference, str(account_id)),
    )
    if not payments:
        raise Error("Subscription checkout not found", 404)
    payment = await Payment(db).verify_payment(payments[0]["reference"])
    return Ok(data={"status": payment["status"]})


@membership.post("/pay-for-member/confirm/")
async def confirm_pay_for_member(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Confirm a 'pay for a member' payment and activate the covered year(s)."""
    membership_manager = MembershipManager(db)
    current_user = serialize_request(current_user)
    if not current_user.get("sub"):
        raise Error("Unauthorized", 401)
    payload = serialize_request(await request.json())
    membership_id = payload.get("membership_id") or payload.get("primary_membership_id")
    if not membership_id:
        raise Error("membership_id is required", 400)
    result = await membership_manager.service.confirm_pay_for_member(str(membership_id))
    return Ok(message="Payment confirmed.", data=serialize_response(result))


@membership.post("/manual/", status_code=status.HTTP_201_CREATED)
async def create_member_with_account(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Manually create a member along with the associated account.
    Handicap can only be set by admins.
    """
    from src.core.auth import auth

    membership_manager = MembershipManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'memberships', MANAGE)

    payload = serialize_request(await request.json())

    # Only setting an actual handicap is admin-only; the create form always
    # sends handicap (null when left blank), so gate on a real value, not the
    # mere presence of the key -- otherwise no non-admin role can ever create.
    if payload.get("handicap") not in (None, ""):
        require_admin(current_user)

    result = await membership_manager.service.create_member_with_account(
        payload, membership_manager.auth
    )

    return Ok(
        message="Member created successfully",
        data=serialize_response(result),
    )


@membership.post("/{membership_id}/confirm-payment/")
async def confirm_payment_and_activate(
    membership_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Confirm payment and activate membership subscription.

    Only the membership's owner or staff may trigger this; activation still
    requires the provider (Paystack / Apple) to confirm the payment inside
    the service.
    """
    membership_manager = MembershipManager(db)
    current_user = serialize_request(
        getattr(request.state, "current_user", None) or {}
    )
    if not current_user.get("sub"):
        raise Error("Authentication required", 401)
    if not has_access(current_user, ["memberships", "payments"], MANAGE):
        membership_row = await membership_manager.get_data(
            "account_memberships", filters={"id": membership_id}
        )
        if not membership_row:
            raise Error("Not found", 404)
        if str(membership_row.get("account_id")) != str(current_user.get("sub")):
            raise Error("Forbidden", 403)
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}

    result = await membership_manager.service.confirm_payment_and_activate(
        membership_id=membership_id,
        provider=payload.get("provider", "paystack"),
        receipt_data=payload.get("receipt_data"),
        expected_product_id=payload.get("expected_product_id"),
        expected_bundle_id=payload.get("expected_bundle_id"),
    )

    return Ok(data=serialize_response(result))


@membership.post("/{membership_id}/cancel/")
async def cancel_membership(
    membership_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Cancel a membership subscription.
    """
    membership_manager = MembershipManager(db)
    current_user = serialize_request(current_user)
    if isinstance(current_user, dict):
        membership = await membership_manager.get_data(
            "account_memberships", filters={"id": membership_id}
        )
        membership_account_id = membership.get("account_id") if membership else None
        # account_id is a UUID from the DB; sub is a string from the token.
        # Compare as text, or the owner never matches and gets 403 on their
        # own membership (the tee-time cancel bug, same shape).
        is_owner = (
            membership_account_id is not None
            and str(membership_account_id) == str(current_user.get("sub"))
        )
        if not is_owner:
            authz = membership_manager.auth
            require_access(current_user, 'memberships', MANAGE)

    # Handle optional request body
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}
    cancellation_reason = payload.get("cancellation_reason")

    success = await membership_manager.cancel_membership(
        membership_id, cancellation_reason
    )

    return Ok(data={"message": "Membership cancelled successfully"})


BULK_REMOVE_MAX = 10000


@membership.post("/accounts/bulk-remove-membership/")
async def bulk_remove_membership(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Admin: remove the membership records of many members at once. The people
    keep their accounts, wallets, bookings and rounds and become regular
    golfers. Body: {"account_ids": [...]} or {"all_matching": true,
    "filters": {"year", "status", "query"}} (everyone the list shows).
    """
    membership_manager = MembershipManager(db)
    require_access(serialize_request(current_user), 'memberships', MANAGE)
    body = await request.json()
    if not isinstance(body, dict):
        raise Error("Request body must be an object", 400)

    ids = body.get("account_ids") or []
    if body.get("all_matching"):
        filters = {
            k: v for k, v in (body.get("filters") or {}).items()
            if k in ("year", "status", "query") and v not in (None, "")
        }
        filters.update({"page": 1, "page_size": BULK_REMOVE_MAX, "match_tybid": True})
        result = await membership_manager.repository.get_all_members_with_filters(filters=filters)
        ids = [m.get("account_id") or m.get("id") for m in result.get("members") or []]

    valid = []
    for value in ids:
        try:
            valid.append(str(UUID(str(value))))
        except (TypeError, ValueError):
            raise Error(f"Invalid account id: {value}", 400)
    valid = list(dict.fromkeys(valid))
    if not valid:
        raise Error("Select at least one member", 400)
    if len(valid) > BULK_REMOVE_MAX:
        raise Error(f"At most {BULK_REMOVE_MAX} members at a time", 400)

    rows = await db.select(
        "DELETE FROM account_memberships WHERE account_id = ANY($1::uuid[]) RETURNING account_id",
        (valid,),
    )
    members = len({str(r["account_id"]) for r in rows or []})
    logger.info(
        f"Bulk membership removal by {serialize_request(current_user).get('sub')}: "
        f"{len(rows or [])} memberships from {members} members"
    )
    return Ok(
        message=f"Removed membership from {members} member{'s' if members != 1 else ''}",
        data={"members": members, "memberships_removed": len(rows or [])},
    )


@membership.delete("/accounts/{account_id}/")
async def delete_member(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Delete or deactivate a member and their memberships.
    """
    membership_manager = MembershipManager(db)
    current_user = serialize_request(current_user)
    if isinstance(current_user, dict):
        require_access(current_user, "memberships", MANAGE)
    query_params = serialize_request(dict(request.query_params))

    hard_delete = (
        str(
            query_params.get("hardDelete") or query_params.get("hard_delete")
        ).lower()
        == "true"
    )
    delete_memberships = (
        str(
            query_params.get("deleteMemberships")
            or query_params.get("delete_memberships", "true")
        ).lower()
        == "true"
    )

    result = await membership_manager.delete_member(
        account_id,
        hard_delete=hard_delete,
        delete_memberships=delete_memberships,
    )

    message = (
        "Member deleted successfully"
        if result.get("hardDeleted")
        else "Member deactivated successfully"
    )

    return Ok(message=message, data=serialize_response(result))


@membership.get("/renewal-settings/")
async def get_renewal_settings_route(
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """The annual-subscription deadline, reminder schedule and messages (staff)."""
    from .renewal_settings import get_renewal_settings, render_message

    require_access(current_user, "memberships", VIEW)
    settings = await get_renewal_settings(db, fresh=True)
    return Ok(
        message="Renewal settings",
        data={**settings, "preview": render_message(settings)},
    )


@membership.put("/renewal-settings/")
async def update_renewal_settings_route(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Change the deadline, reminder interval or messages (Admin/Staff only)."""
    from .renewal_settings import render_message, save_renewal_settings

    require_access(current_user, "memberships", MANAGE)
    payload = serialize_request(await request.json())
    settings = await save_renewal_settings(db, payload)
    logger.info(f"Membership renewal settings updated by {current_user.get('sub')}: {settings}")
    return Ok(
        message="Renewal settings saved",
        data={**settings, "preview": render_message(settings)},
    )


@membership.post("/plans/", status_code=status.HTTP_201_CREATED)
async def create_membership_plan(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Create a new membership plan and automatically sync it to Paystack (Admin/Staff only).
    """
    from src.core.auth import auth

    require_access(current_user, 'memberships', MANAGE)

    membership_manager = MembershipManager(db)
    payload = serialize_request(await request.json())

    result = await membership_manager.create_membership_plan(payload)

    return Ok(
        message="Membership plan created and synced to Paystack successfully",
        data=serialize_response(result),
    )


@membership.put("/plans/{plan_id}/")
async def update_membership_plan(
    plan_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Update a membership plan and automatically sync changes to Paystack (Admin/Staff only).
    """
    from src.core.auth import auth

    require_access(current_user, 'memberships', MANAGE)

    membership_manager = MembershipManager(db)
    payload = serialize_request(await request.json())

    result = await membership_manager.update_membership_plan(plan_id, payload)

    return Ok(
        message="Membership plan updated and synced to Paystack successfully",
        data=serialize_response(result),
    )


@membership.delete("/plans/{plan_id}/")
async def delete_membership_plan(
    plan_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Delete or deactivate a membership plan.
    """
    membership_manager = MembershipManager(db)
    if isinstance(current_user, dict):
        require_access(current_user, "memberships", MANAGE)
    query_params = serialize_request(dict(request.query_params))

    force = str(query_params.get("force")).lower() == "true"
    hard_delete = (
        str(
            query_params.get("hardDelete") or query_params.get("hard_delete")
        ).lower()
        == "true"
    )

    result = await membership_manager.delete_membership_plan(
        plan_id, force=force, hard_delete=hard_delete
    )

    message = (
        "Membership plan deleted successfully"
        if result.get("hardDeleted")
        else "Membership plan deactivated successfully"
    )

    return Ok(message=message, data=serialize_response(result))


@membership.get("/accounts/")
async def get_members_list(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all members with account and membership details.

    Staff get the full records. Any other signed-in user (the mobile app's
    "suggested players" list) gets a reduced directory view with no contact
    details or TYBID, and a capped page size.
    """
    membership_manager = MembershipManager(db)
    current_user = serialize_request(
        getattr(request.state, "current_user", None) or {}
    )
    if not current_user.get("sub"):
        raise Error("Authentication required", 401)
    is_staff = has_access(current_user, ["memberships", "accounts"], VIEW)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    filters = {}
    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value

    # Only staff may find people by TYBID (a login identifier).
    filters["match_tybid"] = bool(is_staff)
    # The members list is people with a membership: searching it must not
    # pull in staff or golfers who never had one.
    filters["members_only"] = True
    if not is_staff:
        filters["page_size"] = clamp_page_size(
            filters.get("page_size"), default=20
        )

    result = await membership_manager.repository.get_all_members_with_filters(
        filters=filters
    )

    members = result.get("members", [])
    if not is_staff:
        members = [to_directory_entry(m) for m in members or []]

    return OkList(
        data=serialize_response(members),
        meta=serialize_response(result.get("meta", {})),
    )


@membership.get("/accounts/{account_id}/")
async def get_account_membership_details(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get detailed membership information for a specific account (self or staff).
    """
    current_user = serialize_request(
        getattr(request.state, "current_user", None) or {}
    )
    if str(account_id) != str(current_user.get("sub")) and not has_access(current_user, ["memberships", "accounts"], VIEW):
        raise Error("Forbidden", 403)
    membership_manager = MembershipManager(db)

    result = (
        await membership_manager.repository.get_account_membership_details(
            account_id
        )
    )

    return Ok(data=serialize_response(result))


@membership.post("/accounts/{account_id}/memberships/", status_code=status.HTTP_201_CREATED)
async def add_membership_to_account(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Add a membership record to an existing account without changing account profile fields.
    """
    from src.core.auth import auth

    require_access(current_user, ['memberships', 'accounts'], MANAGE)

    membership_manager = MembershipManager(db)
    payload = serialize_request(await request.json())
    query_params = serialize_request(dict(request.query_params))
    year = query_params.get("year")
    if year:
        try:
            year = int(year)
        except ValueError:
            year = None

    payload.pop("account", None)
    result = await membership_manager.service.update_account_membership(
        account_id, payload, year
    )

    return Ok(
        message="Membership added successfully",
        data=serialize_response(result),
    )


@membership.post("/import/", status_code=status.HTTP_201_CREATED)
async def import_members(
    request: Request,
    file: UploadFile = File(None),
    db: Database = Depends(get_db),
):
    """
    Import existing members from Excel, PDF, or JSON data (Admin/Staff only).
    """
    require_access(serialize_request(getattr(request.state, "current_user", None) or {}), "memberships", MANAGE)
    membership_manager = MembershipManager(db)
    query_params = serialize_request(dict(request.query_params))

    format_val = query_params.get("format", "json")
    format_lower = format_val.lower() if format_val else "json"
    update_existing = (
        str(
            query_params.get("updateExisting")
            or query_params.get("update_existing", "true")
        ).lower()
        == "true"
    )

    if format_lower in ("excel", "pdf"):
        form_data = await request.form()
        membership_plan_id = form_data.get("membership_plan_id")

        if not file:
            # Fallback: check if any file is in form_data
            for key, value in form_data.items():
                if isinstance(value, UploadFile):
                    file = value
                    break

        if not file:
            raise Error(
                f"File is required when format is '{format_lower}'. Please ensure the file field is named 'file'.",
                400,
            )

        if format_lower == "excel":
            if not file.filename.lower().endswith((".xlsx", ".xls")):
                raise Error("Only Excel files (.xlsx, .xls) are allowed", 400)

            result = await membership_manager.service.import_existing_members_from_excel(
                file,
                default_plan_id=membership_plan_id if membership_plan_id else None,
                update_existing=update_existing,
            )
        else:
            if not file.filename.lower().endswith(".pdf"):
                raise Error("Only PDF files (.pdf) are allowed", 400)

            result = await membership_manager.service.import_existing_members_from_pdf(
                file,
                default_plan_id=membership_plan_id if membership_plan_id else None,
                update_existing=update_existing,
            )
    else:
        try:
            payload = serialize_request(await request.json())
        except Exception:
            raise Error(
                "Invalid JSON body. For Excel imports, use format=excel. For PDF imports, use format=pdf", 400
            )
        members_data = payload.get("members", [])

        if not members_data or not isinstance(members_data, list):
            raise Error("members array is required", 400)

        # membership_plan_id is now optional - will be inferred from title if not provided
        result = await membership_manager.service.import_existing_members(
            members_data, update_existing=update_existing
        )

    return Ok(
        message="Members imported successfully",
        data=serialize_response(result),
    )


@membership.post("/extract-handicaps/", status_code=status.HTTP_200_OK)
async def extract_handicaps(
    request: Request,
    file: UploadFile = File(...),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Extract handicaps from a PDF file and update matching members.
    """
    from src.core.auth import auth

    require_access(current_user, 'memberships', MANAGE)

    membership_manager = MembershipManager(db)

    if not file.filename.lower().endswith(".pdf"):
        raise Error("Only PDF files are allowed", 400)

    result = await membership_manager.service.extract_handicaps(file)

    return Ok(
        message="Handicaps processed successfully",
        data=serialize_response(result),
    )


@membership.post("/plans/{plan_id}/sync-paystack/")
async def sync_paystack_plan(
    plan_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Sync/create Paystack plan for a membership plan (Admin/Staff only).
    """
    from src.core.auth import auth

    require_access(current_user, 'memberships', MANAGE)

    membership_manager = MembershipManager(db)
    query_params = serialize_request(dict(request.query_params))
    force = str(query_params.get("force", "true")).lower() == "true"

    result = await membership_manager.service.sync_paystack_plan(
        plan_id, force=force
    )

    return Ok(
        message=result.get("message", "Plan synced successfully"),
        data=serialize_response(result),
    )


@membership.post("/plans/sync-paystack/")
async def sync_all_plans_to_paystack(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Sync all membership plans to Paystack (Admin/Staff only).
    """
    from src.core.auth import auth

    require_access(current_user, 'memberships', MANAGE)

    membership_manager = MembershipManager(db)
    query_params = serialize_request(dict(request.query_params))
    force = str(query_params.get("force", "false")).lower() == "true"

    result = await membership_manager.service.sync_all_plans_to_paystack()

    return Ok(
        message=f"Synced {result.get('synced')} plans to Paystack",
        data=serialize_response(result),
    )


@membership.post("/reminders/expiry/")
async def send_membership_expiry_reminders(
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Trigger membership expiry reminders (Admin/Staff only).
    """
    from src.core.auth import auth

    require_access(current_user, 'memberships', MANAGE)
    membership_manager = MembershipManager(db)
    result = await membership_manager.service.send_membership_expiry_reminders()
    return Ok(data=serialize_response(result))


@membership.post("/admin/cancel-recurring/")
async def cancel_recurring_billing(
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Turn Paystack recurring membership billing off (Admin/Staff only):
    disables every Paystack subscription once, switches auto-renewal off and
    tells each affected member once. Idempotent -- the startup worker runs
    the same pass; already-handled subscriptions/members are skipped.
    """
    require_access(current_user, 'memberships', MANAGE)
    from .billing import cancel_paystack_recurring

    result = await cancel_paystack_recurring(db)
    return Ok(
        message=(
            f"Disabled {len(result['disabled'])} Paystack subscription(s); "
            f"{len(result['failed'])} will be retried."
        ),
        data=serialize_response(result),
    )


@membership.get("/search/")
async def search_members(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Search for members by Name, Tybid, Username, or Membership ID.
    """
    membership_manager = MembershipManager(db)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    query = query_params.get("query")
    if not query or len(query.strip()) < 1:
        from oguild.response import Error

        raise Error(
            "Search term (query parameter) is required and must not be empty",
            400,
        )

    page = clamp_page(query_params.get("page"))
    page_size = clamp_page_size(query_params.get("page_size"), default=20)

    result = await membership_manager.repository.search_members(
        query, page, page_size, match_tybid=False
    )

    # Public route: never expose contact details / payment data / TYBID;
    # each person is identified by their opaque public_id instead. Account
    # ids (to add a player to a booking or round) are for signed-in players
    # only, so a stranger can't harvest them.
    result = scrub_public_pii(result)
    if not signed_in_account_id(request):
        for member in (result or {}).get("members") or []:
            if isinstance(member, dict):
                member.pop("id", None)
                member.pop("account_id", None)
    return Ok(data=result)


@membership.get("/public/plans/")
async def list_public_plans(db: Database = Depends(get_db)):
    """Public repository: the active plans, for a join request or a plan correction."""
    from .change_requests import MemberChangeRequests

    return Ok(data=serialize_response(await MemberChangeRequests(db).public_plans()))


@membership.post("/public/join/")
async def submit_join_request(
    request: Request,
    changes: str = Form("{}"),
    email: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    db: Database = Depends(get_db),
):
    """Public repository: someone who isn't listed asks to be added (staff review)."""
    import json

    from src.core import rate_limit

    from .change_requests import MemberChangeRequests, clean_contact, public_photo_ok

    client_ip = request.client.host if request.client else "unknown"
    if rate_limit.ENABLED and not await rate_limit.hit(f"member-join:ip:{client_ip}", 5, 3600):
        raise rate_limit.too_many_requests(3600)
    try:
        parsed = json.loads(changes or "{}")
    except ValueError:
        raise Error("Changes must be JSON", 400)
    clean_contact(email, phone)  # refuse before storing a photo
    photo_url = None
    if photo is not None and photo.filename:
        public_photo_ok(photo.content_type, photo.size)
        saved = await media_service.save_upload(
            file=photo, original_name=photo.filename, save_to_db=True, db=db,
            uploaded_by=None, bucket_name="membership",
        )
        photo_url = saved.get("file_url")
    result = await MemberChangeRequests(db).submit_join(parsed, photo_url=photo_url, email=email, phone=phone)
    return Ok(message="Sent for review", data=serialize_response(result))


@membership.get("/public/{public_id}/")
async def get_member_by_public_id(
    public_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Public member card (statistics and membership information) by the
    person's opaque public id. Replaces the old public TYBID lookup.
    """
    membership_manager = MembershipManager(db)
    result = await membership_manager.get_member_by_public_id(public_id)
    return Ok(data=serialize_response(scrub_public_pii(result)))


@membership.post("/public/{public_id}/requests/")
async def submit_member_change_request(
    public_id: str,
    request: Request,
    kind: str = Form(...),
    changes: str = Form("{}"),
    email: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    db: Database = Depends(get_db),
):
    """
    Public repository: a member updates their details (kind=profile, applied
    at once) or a family / corporate member adds someone their membership
    covers (kind=add_member, waits for staff review). Email and phone are
    compulsory and kept with the request, not written to the account.
    """
    import json

    from src.core import rate_limit

    from .change_requests import MemberChangeRequests, public_photo_ok

    client_ip = request.client.host if request.client else "unknown"
    if rate_limit.ENABLED and not await rate_limit.hit(f"member-requests:ip:{client_ip}", 10, 3600):
        raise rate_limit.too_many_requests(3600)
    await rate_limit.enforce_identifier("member-requests", public_id, 10, 86400)
    try:
        parsed = json.loads(changes or "{}")
    except ValueError:
        raise Error("Changes must be JSON", 400)

    queue = MemberChangeRequests(db)
    await queue._member(public_id)  # 404 before storing a photo for nobody
    photo_url = None
    if photo is not None and photo.filename:
        public_photo_ok(photo.content_type, photo.size)
        saved = await media_service.save_upload(
            file=photo, original_name=photo.filename, save_to_db=True, db=db,
            uploaded_by=None, bucket_name="membership",
        )
        photo_url = saved.get("file_url")
    result = await queue.submit(public_id, kind, parsed, photo_url=photo_url, email=email, phone=phone)
    return Ok(
        message="Details updated" if result.get("applied") else "Sent for review",
        data=serialize_response(result),
    )


@membership.post("/public/{public_id}/requests/members/")
async def submit_member_additions(
    public_id: str,
    request: Request,
    members: str = Form("[]"),
    email: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    db: Database = Depends(get_db),
):
    """
    Public repository: a family / corporate main member adds several people
    in one go. `members` is a JSON list of people (same fields as
    kind=add_member); `photo_<n>` is the optional photo of person n (from 0).
    Each person becomes their own request for staff review; all or none are queued.
    """
    import json

    from starlette.datastructures import UploadFile as StarletteUpload

    from src.core import rate_limit

    from .change_requests import MemberChangeRequests, public_photo_ok

    client_ip = request.client.host if request.client else "unknown"
    if rate_limit.ENABLED and not await rate_limit.hit(f"member-requests:ip:{client_ip}", 10, 3600):
        raise rate_limit.too_many_requests(3600)
    await rate_limit.enforce_identifier("member-requests", public_id, 10, 86400)
    try:
        parsed = json.loads(members or "[]")
    except ValueError:
        raise Error("Members must be JSON", 400)

    queue = MemberChangeRequests(db)
    people = await queue.check_add_members(public_id, parsed, email, phone)
    form = await request.form()
    photos = []
    for n in range(len(people)):
        photo = form.get(f"photo_{n}")
        photo = photo if isinstance(photo, StarletteUpload) and photo.filename else None
        if photo is not None:
            public_photo_ok(photo.content_type, photo.size)
        photos.append(photo)
    photo_urls = []
    for photo in photos:
        if photo is None:
            photo_urls.append(None)
            continue
        saved = await media_service.save_upload(
            file=photo, original_name=photo.filename, save_to_db=True, db=db,
            uploaded_by=None, bucket_name="membership",
        )
        photo_urls.append(saved.get("file_url"))
    result = await queue.submit_members(public_id, people, photo_urls=photo_urls, email=email, phone=phone)
    return Ok(message="Sent for review", data=serialize_response(result))


@membership.get("/change-requests/")
async def list_member_change_requests(
    request: Request,
    status: Optional[str] = Query("pending"),
    page: Optional[int] = Query(1),
    page_size: Optional[int] = Query(50),
    kind: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    sort: Optional[str] = Query(None),
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Staff: member corrections and family / corporate additions, filterable and paged."""
    from .change_requests import MemberChangeRequests, staff_filter_date, staff_filter_kind, staff_list_params

    require_access(serialize_request(current_user), "memberships", VIEW)
    result = await MemberChangeRequests(db).list_requests(
        staff_list_params(status),
        clamp_page(page),
        clamp_page_size(page_size, default=50, maximum=100),
        kind=staff_filter_kind(kind),
        q=(q or "").strip()[:100] or None,
        date_from=staff_filter_date(date_from, "date_from"),
        date_to=staff_filter_date(date_to, "date_to"),
        sort=sort if sort in ("newest", "oldest") else None,
    )
    return Ok(data=serialize_response(result))


@membership.post("/change-requests/{request_id}/{decision}/")
async def review_member_change_request(
    request_id: UUID,
    decision: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Staff: approve (applies it) or reject a member's request. Body: {"note"}."""
    from .change_requests import MemberChangeRequests

    user = serialize_request(current_user)
    require_access(user, "memberships", MANAGE)
    try:
        body = await request.json()
    except Exception:
        body = {}
    note = (str((body or {}).get("note") or "").strip()[:1000]) or None
    queue = MemberChangeRequests(db)
    if decision == "approve":
        result = await queue.approve(str(request_id), user.get("sub"), note)
    elif decision == "reject":
        result = await queue.reject(str(request_id), user.get("sub"), note)
    else:
        raise Error("Decision must be approve or reject", 400)
    return Ok(message=f"Request {result['status']}", data=serialize_response(result))


@membership.post("/change-requests/accounts/{account_id}/{action}/")
async def lock_member_repository_profile(
    account_id: UUID,
    action: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Staff: lock a member's repository profile, or unlock it for one more update."""
    from .change_requests import MemberChangeRequests

    require_access(serialize_request(current_user), "memberships", MANAGE)
    if action not in ("lock", "unlock"):
        raise Error("Action must be lock or unlock", 400)
    result = await MemberChangeRequests(db).set_repository_lock(str(account_id), action == "lock")
    return Ok(message="Repository profile locked" if action == "lock" else "Repository profile unlocked", data=result)


@membership.get("/tybid/")
async def get_member_by_tybid(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Member details by TYBID (staff only: TYBIDs are login identifiers and are
    not public; public pages use /memberships/public/{public_id}/).
    """
    current_user = serialize_request(
        getattr(request.state, "current_user", None) or {}
    )
    require_access(current_user, ['memberships', 'accounts', 'starter'], VIEW)
    membership_manager = MembershipManager(db)
    query_params = serialize_request(dict(request.query_params))
    tybid = query_params.get("tybid")

    if not tybid:
        raise Error("tybid is required", 422)

    result = await membership_manager.get_member_by_tybid(tybid)

    return Ok(data=serialize_response(result))


@membership.get("/golfers/ranked/")
async def get_ranked_golfers(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all golfers ranked by scores and performance.
    This is a public repository endpoint for viewing golfer rankings.
    """

    membership_manager = MembershipManager(db)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    sort_by = query_params.get("sort_by", "best_score")
    order = query_params.get("order_by", "asc")
    page = clamp_page(query_params.get("page"))
    page_size = clamp_page_size(query_params.get("page_size"), default=50)

    result = await membership_manager.get_all_golfers_ranked(
        sort_by=sort_by, order=order, page=page, page_size=page_size
    )

    # Public: only the opaque public id per golfer, never the TYBID.
    result["golfers"] = [
        {"public_id": str(item.get("public_id")), "rank": item.get("rank")}
        for item in result.get("golfers", [])
        if item.get("public_id") is not None
    ]

    return Ok(data=serialize_response(result))


@membership.get("/golfers/compare/")
async def compare_golfers(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get comprehensive head-to-head comparison between two golfers.
    Shows scores, ranks, handicaps, dates of plays, and head-to-head record.
    This is a public repository endpoint for comparing golfer performances.
    """
    membership_manager = MembershipManager(db)
    query_params = serialize_request(dict(request.query_params))
    public_id_a = query_params.get("public_id_a")
    public_id_b = query_params.get("public_id_b")

    if not public_id_a or not public_id_b:
        raise Error("Both public_id_a and public_id_b are required", 422)

    result = await membership_manager.get_head_to_head_comparison(
        public_id_a, public_id_b
    )

    return Ok(data=serialize_response(scrub_public_pii(result)))


@membership.get("/report/")
async def generate_members_report(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Generate members report in specified format (PDF, Excel, CSV, or JSON).
    The file is uploaded to MinIO and a download URL is returned.
    Admin/Staff only.
    """
    require_access(serialize_request(getattr(request.state, "current_user", None) or {}), "memberships", VIEW)
    membership_manager = MembershipManager(db)
    query_params = serialize_request(dict(request.query_params))

    # After serialize_request, keys are converted to snake_case (e.g., useNa -> use_na)
    use_na = str(query_params.get("use_na", "true")).lower() == "true"
    exclude_initials = (
        str(query_params.get("exclude_initials", "true")).lower() == "true"
    )

    result = await membership_manager.service.generate_members_report(
        format=query_params.get("format", "pdf"),
        status_filter=query_params.get("status"),
        title=query_params.get("title", "TYB-IGCC MEMBERS LIST"),
        exclude_members=parse_csv_string(query_params.get("exclude_members")),
        exclude_fields=parse_csv_string(query_params.get("exclude_fields"), lower=True),
        sort_by=query_params.get("sort_by", "last_name"),
        sort_order=query_params.get("sort_order", "asc"),
        use_na=use_na,
        exclude_initials=exclude_initials,
        empty_status_text=query_params.get("empty_status_text", "Unpaid"),
        text_align=query_params.get("text_align", "center"),
        exclude_status=parse_csv_string(query_params.get("exclude_status"), lower=True),
        # The page's own filters and sort ("list_*"), so the export matches the screen.
        list_filters={
            key: query_params[f"list_{key}"]
            for key in ("year", "status", "plan_id", "query", "sort_by", "sort_dir")
            if query_params.get(f"list_{key}")
        } or None,
    )

    return Ok(
        message=f"Members report generated successfully in {str(query_params.get('format', 'pdf')).upper()} format",
        data=serialize_response(result),
    )


@membership.put("/accounts/{account_id}/")
async def update_member(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Update member details (Authenticated).
    Admins can update any member.
    Members can update their own details (if account_id matches token sub).
    """
    from src.core.auth import auth

    membership_manager = MembershipManager(db)

    # Either a role that manages members, or updating own profile
    is_admin = has_access(current_user, ["memberships", "accounts"], MANAGE)
    is_self = current_user.get("sub") == account_id

    if not (is_admin or is_self):
        raise Error("Permission denied", 403)

    payload = serialize_request(await request.json())

    # Never write a raw body onto `accounts`: go through the profile update,
    # which only touches an allow-list of fields and gates account_type /
    # is_active on admin. Players changing their own row can't touch their
    # handicap (that goes through handicap requests) or point their photo at
    # an arbitrary URL (photos go through the upload endpoint).
    from src.modules.account.service import AccountService

    is_full_admin = auth.check_permission(current_user, ["admin"])
    if not is_admin:
        payload = {
            k: v
            for k, v in payload.items()
            if k not in {"handicap", "playing_hcp", "profile_image_url", "club_id"}
        }
    result = await AccountService(db).update_account_profile(
        account_id,
        payload,
        allow_account_type_change=is_full_admin,
        allow_status_change=is_full_admin,
    )

    return Ok(
        message="Member data updated successfully",
        data=serialize_response(result),
    )


@membership.put("/public/update/")
async def public_update_membership_data(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update a member record identified by 'tybid'. Staff only: this used to be
    public, which let anyone rewrite any member's account (email, role,
    password hash) knowing only their TYBID.
    """
    from src.core.auth import auth

    current_user = serialize_request(getattr(request.state, "current_user", None) or {})
    require_access(current_user, 'memberships', MANAGE)
    membership_manager = MembershipManager(db)
    payload = serialize_request(await request.json())
    query_params = serialize_request(dict(request.query_params))

    tybId = query_params.get("tybid") or payload.get("tyb_id")
    if not tybId:
        raise Error("tybid is required", 400)

    result = await membership_manager.service.update_public_member_data(
        tybId, payload
    )

    return Ok(
        message="Membership data updated successfully",
        data=serialize_response(result),
    )


@membership.put("/account-memberships/{membership_id}/")
async def update_account_membership(
    membership_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Update account membership(s).
    """
    require_access(current_user, ['memberships', 'accounts'], MANAGE)

    payload = serialize_request(await request.json())
    query_params = serialize_request(dict(request.query_params))
    year = query_params.get("year")
    if year:
        try:
            year = int(year)
        except ValueError:
            year = None

    membership_manager = MembershipManager(db)
    result = await membership_manager.service.update_account_membership(
        membership_id, payload, year,
        edited_by_admin=auth.check_permission(current_user, ["admin"]),
    )

    msg = "Membership(s) updated successfully"
    if not result:
        msg = f"No membership records found for the year {year} to update."

    return Ok(
        message=msg,
        data=serialize_response(result),
    )


@membership.delete("/account-memberships/{membership_id}/")
async def delete_account_membership_history(
    membership_id: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Delete membership history record(s) for specified years.
    """
    from src.core.auth import auth

    require_access(current_user, ['memberships', 'accounts'], MANAGE)

    query_params = serialize_request(dict(request.query_params))
    years_str = query_params.get("years")

    # Parse years from query or body
    years_to_delete = []
    try:
        years_to_delete = [int(y) for y in parse_csv_string(years_str)]
    except ValueError:
        raise Error("Invalid year format. Years must be integers.", 400)

    if not years_to_delete:
        try:
            body = await request.json()
            body_years = body.get("years", [])
            if isinstance(body_years, list):
                years_to_delete = [int(y) for y in body_years]
        except Exception:
            pass

    if not years_to_delete:
        raise Error("At least one year is required.", 400)

    membership_manager = MembershipManager(db)
    result = (
        await membership_manager.service.delete_account_membership_history(
            membership_id, years_to_delete
        )
    )

    deleted_years = result.get("deletedYears", [])
    if deleted_years:
        msg = f"Deleted membership history for year(s): {', '.join(map(str, deleted_years))}"
    else:
        msg = "No membership history records found for the specified year(s)"

    return Ok(
        message=msg,
        data=serialize_response(result),
    )
