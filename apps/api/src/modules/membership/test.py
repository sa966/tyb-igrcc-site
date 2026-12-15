"""
Tests for membership module (manager and router-level smoke where applicable).
"""
import pytest
from unittest.mock import AsyncMock, Mock, patch
from oguild.response import Error
from datetime import date, timedelta
from typing import Dict, Any

from reportlab.lib.pagesizes import A4, A3, landscape

from src.core.manager import BaseManager
from src.modules.membership.manager import MembershipManager
from src.modules.membership.service import MembershipService
from fastapi import Request


pytestmark = pytest.mark.asyncio


async def test_members_report_pdf_layout_selects_portrait_a4_for_narrow_tables():
    layout = MembershipService._resolve_members_report_pdf_layout(420)
    assert layout["name"] == "portrait_a4"
    assert layout["pagesize"] == A4
    assert layout["scale"] <= 1.0


async def test_members_report_pdf_layout_selects_landscape_a4_for_medium_tables():
    layout = MembershipService._resolve_members_report_pdf_layout(650)
    assert layout["name"] == "landscape_a4"
    assert layout["pagesize"] == landscape(A4)
    assert layout["scale"] <= 1.0


async def test_members_report_pdf_layout_selects_landscape_a3_for_wide_tables():
    layout = MembershipService._resolve_members_report_pdf_layout(
        900, has_status_columns=True, total_columns=14
    )
    assert layout["name"] == "landscape_a3"
    assert layout["pagesize"] == landscape(A3)
    assert layout["scale"] <= 1.0


async def test_members_report_pdf_layout_falls_back_to_custom_landscape():
    layout = MembershipService._resolve_members_report_pdf_layout(
        2000, has_status_columns=True, total_columns=20
    )
    assert layout["name"] == "custom_landscape"
    assert layout["pagesize"][0] > landscape(A3)[0]
    assert layout["pagesize"][1] == landscape(A3)[1]


# --- Manager Tests ---

async def test_subscribe_to_membership_success(mock_db, sample_account_id):
    manager = MembershipManager(mock_db)
    plan_data = {
        "id": "plan1",
        "plan_name": "Basic",
        "base_price": 1000.0,
        "recurring_fee": 100.0,
        "discount_percentage": 0,
        "duration_months": 12,
        "is_active": True
    }
    account_data = {
        "id": sample_account_id,
        "email": "test@example.com",
        "tybid": "TY/001",
    }
    
    async def mock_get_data(table, filters=None, enrich=False):
        if table == "membership_plans":
            return plan_data
        elif table == "accounts":
            return account_data
        elif table == "payment_types":
            return {"id": "pt1", "code": "membership"}
        return None
    
    # Mocking service.get_data because subscribe_to_membership is on the service
    manager.service.get_data = AsyncMock(side_effect=mock_get_data)
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager.service, "create_data", return_value={"id": "mem1"}):
        with patch.object(manager.service.payment_manager, "initialize_payment", return_value={
            "payment_id": "pay1",
            "payment_reference": "ref1",
            "authorization_url": "http://test.com",
            "access_code": "code1",
            "amount": 1000,
            "status": "pending"
        }):
            with patch("src.utils.identifiers.generate_membership_number_batch", new=AsyncMock(return_value=["MEM001"])):
                with patch.object(manager.notification_service, "publish_user_notification", new_callable=AsyncMock):
                    data = {
                        "membership_plan_id": "plan1",
                        "account_id": sample_account_id
                    }
                    result = await manager.service.subscribe_to_membership(data)
                    assert result["payment_id"] == "pay1"
                    assert "payment_reference" in result


async def test_confirm_payment_and_activate_success(mock_db):
    manager = MembershipManager(mock_db)
    # We mock the service method directly as we are testing the manager's delegation/wrapper or just confirming the service logic if we were testing service directly.
    # Since Manager delegates to Service, testing Service method directly here is fine but we initiated Manager.
    
    manager.service.confirm_payment_and_activate = AsyncMock(return_value={"status": "success"})
    result = await manager.service.confirm_payment_and_activate("mem1")
    assert result["status"] == "success"


async def test_cancel_membership_success(mock_db):
    manager = MembershipManager(mock_db)
    membership_data = {
        "id": "mem1",
        "status": "active"
    }
    manager.get_data = AsyncMock(return_value=membership_data)
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager, "update_data", return_value=True):
        result = await manager.cancel_membership("mem1")
        assert result is True


async def test_delete_member_success(mock_db, sample_account_id):
    manager = MembershipManager(mock_db)
    account_data = {"id": sample_account_id}
    
    manager.get_data = AsyncMock(return_value=account_data)
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    manager.repository.delete_account_related_data = AsyncMock()
    
    with patch.object(manager, "update_data", return_value=True):
        result = await manager.delete_member(sample_account_id)
        assert "accountId" in result
        assert result["hardDeleted"] is False


async def test_delete_membership_plan_success(mock_db):
    manager = MembershipManager(mock_db)
    plan_data = {"id": "plan1"}
    manager.get_data = AsyncMock(return_value=plan_data)
    manager.repository.get_memberships_by_plan = AsyncMock(return_value=[])
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager, "update_data", return_value=True):
        result = await manager.delete_membership_plan("plan1")
        assert "planId" in result


# --- Router Tests ---

async def test_subscribe_to_membership_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.membership.router import subscribe_to_membership
    
    mock_request.json = AsyncMock(return_value={"membership_plan_id": "plan1"})
    mock_request.state.current_user = {"sub": sample_account_id}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.service.subscribe_to_membership = AsyncMock(return_value={
            "membership_id": "mem1",
            "payment_reference": "ref1"
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await subscribe_to_membership(
            mock_request, mock_db, {"sub": sample_account_id}
        )
        assert result is not None


async def test_create_member_with_account_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import create_member_with_account
    
    mock_request.json = AsyncMock(return_value={
        "first_name": "John",
        "last_name": "Doe",
        "email": "john@example.com"
    })
    mock_request.state.current_user = {"sub": "user1", "account_type": "admin"}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.service.create_member_with_account = AsyncMock(return_value={"id": "member-123"})
        
        # Patch auth to allow permission check
        with patch("src.core.auth.auth.require_permission"):
             result = await create_member_with_account(mock_request, mock_db)
             assert result is not None


async def test_import_members_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import import_members
    from fastapi import UploadFile
    
    mock_file = Mock(spec=UploadFile)
    mock_file.filename = "members.xlsx"
    mock_file.read = AsyncMock(return_value=b"data")
    
    # Mock form data for excel upload
    mock_request.query_params = {"format": "excel"}
    mock_request.state.current_user = {"sub": "staff-1", "account_type": "staff"}
    mock_request.form = AsyncMock(return_value={"membership_plan_id": "plan-123", "file": mock_file})
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.service.import_existing_members_from_excel = AsyncMock(return_value={"imported": 1})
        
        result = await import_members(mock_request, mock_file, mock_db)
        assert result is not None


async def test_delete_member_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import delete_member
    
    mock_request.query_params = {"hardDelete": "false", "deleteMemberships": "true"}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.delete_member = AsyncMock(return_value={"hardDeleted": False})
        
        result = await delete_member("account-123", mock_request, mock_db)
        assert result is not None


async def test_compare_golfers_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import compare_golfers
    
    mock_request.query_params = {"public_id_a": "p-a", "public_id_b": "p-b"}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.get_head_to_head_comparison = AsyncMock(return_value={"comparison": []})
        
        result = await compare_golfers(mock_request, mock_db)
        assert result is not None


async def test_get_member_by_tybid_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import get_member_by_tybid
    
    mock_request.query_params = {"tybid": "TYB123"}
    mock_request.state.current_user = {"sub": "staff-1", "account_type": "staff"}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.get_member_by_tybid = AsyncMock(return_value={"id": "member-123"})
        
        result = await get_member_by_tybid(mock_request, mock_db)
        assert result is not None


async def test_sync_paystack_plan_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import sync_paystack_plan
    
    mock_request.query_params = {"force": "true"}
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.service.sync_paystack_plan = AsyncMock(return_value={"synced": True})
        
        with patch("src.core.auth.auth.require_permission"):
            result = await sync_paystack_plan("plan-123", mock_request, mock_db, mock_current_user)
            assert result is not None


async def test_sync_all_plans_to_paystack_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import sync_all_plans_to_paystack
    
    mock_request.query_params = {"force": "false"}
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.service.sync_all_plans_to_paystack = AsyncMock(return_value={"synced": 5})
        
        with patch("src.core.auth.auth.require_permission"):
            result = await sync_all_plans_to_paystack(mock_request, mock_db, mock_current_user)
            assert result is not None


async def test_get_account_membership_details_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import get_account_membership_details
    mock_request.state.current_user = {"sub": "account-123", "account_type": "golfer"}
    
    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.repository.get_account_membership_details = AsyncMock(return_value={"id": "mem-123"})
        
        result = await get_account_membership_details("account-123", mock_request, mock_db)
        assert result is not None


async def test_add_membership_to_account_endpoint_smoke(mock_db, mock_request):
    from src.modules.membership.router import add_membership_to_account

    mock_request.json = AsyncMock(return_value={
        "membership_plan_id": "plan-123",
        "status": "active",
    })
    mock_request.query_params = {"year": "2026"}
    mock_request.state.current_user = {"sub": "user1", "account_type": "admin"}

    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.service.update_account_membership = AsyncMock(return_value=[{"id": "mem-123"}])
        with patch("src.core.auth.auth.require_permission"):
            result = await add_membership_to_account(
                "account-123",
                mock_request,
                mock_db,
                {"sub": "user1", "account_type": "admin"},
            )
            assert result is not None


async def test_confirm_payment_and_activate_endpoint_public_membership_id(
    mock_db, mock_request
):
    from src.modules.membership.router import confirm_payment_and_activate

    mock_request.json = AsyncMock(return_value={})
    mock_request.state.current_user = {"sub": "owner-1", "account_type": "golfer"}

    with patch("src.modules.membership.router.MembershipManager") as mock_mgr:
        mock_mgr.return_value.get_data = AsyncMock(
            return_value={"id": "mem-123", "account_id": "owner-1"}
        )
        mock_mgr.return_value.service.confirm_payment_and_activate = AsyncMock(
            return_value={"status": "success"}
        )

        result = await confirm_payment_and_activate(
            "mem-123",
            mock_request,
            mock_db,
        )
        assert result is not None


# ------------------------------------------------------------ audit fixes

from fastapi import HTTPException  # noqa: E402


def _req(user=None, query=None, body=None):
    r = Mock()
    r.state = Mock()
    r.state.current_user = user if user is not None else {}
    r.query_params = query or {}
    r.json = AsyncMock(return_value=body or {})
    r.form = AsyncMock(return_value={})
    return r


GOLFER = {"sub": "golfer-1", "account_type": "golfer"}
STAFF = {"sub": "staff-1", "account_type": "staff"}


async def test_staff_only_membership_routes_reject_golfers(mock_db):
    from src.modules.membership import router as r

    with patch("src.modules.membership.router.MembershipManager"):
        for call in (
            lambda: r.import_members(_req(GOLFER, {"format": "json"}, {"members": [{}]}), None, mock_db),
            lambda: r.generate_members_report(_req(GOLFER), mock_db),
            lambda: r.create_member_with_account(_req(GOLFER, body={"first_name": "A"}), mock_db),
        ):
            with pytest.raises(HTTPException) as exc:
                await call()
            assert exc.value.status_code == 403


async def test_account_membership_details_self_or_staff(mock_db):
    from src.modules.membership.router import get_account_membership_details

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.repository.get_account_membership_details = AsyncMock(return_value={})
        with pytest.raises(HTTPException) as exc:
            await get_account_membership_details("someone-else", _req(GOLFER), mock_db)
        assert exc.value.status_code == 403
        await get_account_membership_details("someone-else", _req(STAFF), mock_db)


async def test_members_list_is_reduced_for_non_staff(mock_db):
    import json
    from src.modules.membership.router import get_members_list

    member = {
        "id": "m1", "account_id": "a1", "first_name": "Ada", "last_name": "L",
        "email": "ada@x.com", "date_of_birth": "1990-01-01", "tybNumber": "TYB/1",
        "form_url": "https://x/form.pdf", "handicap": 9,
    }
    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.repository.get_all_members_with_filters = AsyncMock(
            return_value={"members": [dict(member)], "meta": {}}
        )
        res = await get_members_list(_req(GOLFER, {"page_size": "500"}), mock_db)
        filters = mgr.return_value.repository.get_all_members_with_filters.call_args.kwargs["filters"]
        assert filters["page_size"] == 50
        body = json.dumps(json.loads(res.body)) if hasattr(res, "body") else str(res)
        assert "ada@x.com" not in body and "TYB/1" not in body and "form.pdf" not in body
        assert "Ada" in body

        staff_res = await get_members_list(_req(STAFF), mock_db)
        staff_body = staff_res.body.decode() if hasattr(staff_res, "body") else str(staff_res)
        assert "ada@x.com" in staff_body


async def test_public_search_scrubs_pii_and_caps_page_size(mock_db):
    from src.modules.membership.router import search_members

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.repository.search_members = AsyncMock(return_value={
            "members": [{"first_name": "Ada", "email": "a@x.com", "date_of_birth": "1990-01-01",
                         "phone_number": "+234", "tybNumber": "TYB/1", "form_url": "u"}],
            "meta": {},
        })
        await search_members(_req(query={"query": "ada", "page_size": "1000"}), mock_db)
        args = mgr.return_value.repository.search_members.call_args.args
        assert args[2] == 50


async def test_scrub_public_pii_recurses():
    from src.modules.membership.util import scrub_public_pii

    data = {
        "account": {"email": "a@x.com", "phoneNumber": "1", "dateOfBirth": "d", "first_name": "A",
                    "address": {"city": "x"}, "password_hash": "h"},
        "memberships": [{"payment": {"reference": "r"}, "paystack_subscription_code": "s", "status": "active"}],
        "tybid": "TYB/1",
    }
    out = scrub_public_pii(data)
    # TYBIDs are login identifiers: never in a public payload.
    assert out == {
        "account": {"first_name": "A"},
        "memberships": [{"status": "active"}],
    }


async def test_public_member_card_and_compare_hide_pii_and_tybid(mock_db):
    from src.modules.membership.router import compare_golfers, get_member_by_public_id

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.get_member_by_public_id = AsyncMock(
            return_value={
                "account": {"email": "a@x.com", "first_name": "A", "tybid": "T001",
                            "public_id": "11111111-1111-1111-1111-111111111111"},
                "tybid": "T001",
            }
        )
        res = await get_member_by_public_id(
            "11111111-1111-1111-1111-111111111111", _req(), mock_db
        )
        assert b"a@x.com" not in res.body and b"T001" not in res.body
        assert b"11111111-1111-1111-1111-111111111111" in res.body
        mgr.return_value.get_head_to_head_comparison = AsyncMock(
            return_value={"golfer_a": {"public_id": "p-a", "account": {"email": "a@x.com", "phone_number": "1", "tybid": "T002"}}}
        )
        res = await compare_golfers(_req(query={"public_id_a": "p-a", "public_id_b": "p-b"}), mock_db)
        assert b"a@x.com" not in res.body and b"T002" not in res.body
        assert mgr.return_value.get_head_to_head_comparison.call_args.args == ("p-a", "p-b")


async def test_tybid_lookup_is_staff_only(mock_db):
    from src.modules.membership.router import get_member_by_tybid

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.get_member_by_tybid = AsyncMock(return_value={"tybid": "T001"})
        for viewer in ({}, GOLFER):
            with pytest.raises(HTTPException) as exc:
                await get_member_by_tybid(_req(viewer, {"tybid": "T001"}), mock_db)
            assert exc.value.status_code == 403
        res = await get_member_by_tybid(_req(STAFF, {"tybid": "T001"}), mock_db)
        assert b"T001" in res.body
        dev = {"sub": "dev-1", "account_type": "dev"}
        res = await get_member_by_tybid(_req(dev, {"tybid": "T001"}), mock_db)
        assert b"T001" in res.body


async def test_ranked_returns_public_ids_not_tybids(mock_db):
    from src.modules.membership.router import get_ranked_golfers

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.get_all_golfers_ranked = AsyncMock(return_value={"golfers": [
            {"public_id": "p-1", "tybid": "T001", "rank": 1, "email": "a@x.com"},
        ]})
        res = await get_ranked_golfers(_req(), mock_db)
        assert b"T001" not in res.body and b"a@x.com" not in res.body
        assert b"p-1" in res.body


async def test_public_search_does_not_match_or_return_tybid(mock_db):
    from src.modules.membership.router import search_members

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.repository.search_members = AsyncMock(return_value={
            "members": [{"first_name": "Ada", "tybNumber": "T001", "public_id": "p-1"}],
            "meta": {},
        })
        res = await search_members(_req(query={"query": "T001"}), mock_db)
        assert mgr.return_value.repository.search_members.call_args.kwargs["match_tybid"] is False
        assert b"T001" not in res.body and b"p-1" in res.body


async def test_members_list_only_staff_search_by_tybid(mock_db):
    from src.modules.membership.router import get_members_list

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.repository.get_all_members_with_filters = AsyncMock(
            return_value={"members": [], "meta": {}}
        )
        await get_members_list(_req(GOLFER, {"query": "T001", "match_tybid": "true"}), mock_db)
        assert mgr.return_value.repository.get_all_members_with_filters.call_args.kwargs["filters"]["match_tybid"] is False
        await get_members_list(_req(STAFF, {"query": "T001"}), mock_db)
        assert mgr.return_value.repository.get_all_members_with_filters.call_args.kwargs["filters"]["match_tybid"] is True


async def test_public_id_route_is_public_but_update_route_is_not():
    import ast
    from pathlib import Path

    from src.core.middleware import AuthMiddleware

    # src.main can't be imported under the test env (prod CORS guard), so
    # read its public route set straight from the source.
    tree = ast.parse(Path(__file__).resolve().parents[2].joinpath("main.py").read_text())
    routes = next(
        ast.literal_eval(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(getattr(t, "id", None) == "public_routes" for t in node.targets)
    )
    mw = AuthMiddleware(app=None, public_routes=routes)
    assert mw.is_public_route("/api/v1/memberships/public/11111111-1111-1111-1111-111111111111/")
    assert not mw.is_public_route("/api/v1/memberships/public/update/")
    assert not mw.is_public_route("/api/v1/memberships/tybid/")


async def test_ranked_page_size_capped(mock_db):
    from src.modules.membership.router import get_ranked_golfers

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.get_all_golfers_ranked = AsyncMock(return_value={"golfers": []})
        await get_ranked_golfers(_req(query={"page_size": "100000"}), mock_db)
        assert mgr.return_value.get_all_golfers_ranked.call_args.kwargs["page_size"] == 50


async def test_confirm_payment_rejects_non_owner(mock_db):
    from src.modules.membership.router import confirm_payment_and_activate

    with patch("src.modules.membership.router.MembershipManager") as mgr:
        mgr.return_value.get_data = AsyncMock(return_value={"id": "m1", "account_id": "owner-1"})
        mgr.return_value.service.confirm_payment_and_activate = AsyncMock()
        with pytest.raises(HTTPException) as exc:
            await confirm_payment_and_activate("m1", _req(GOLFER), mock_db)
        assert exc.value.status_code == 403
        mgr.return_value.service.confirm_payment_and_activate.assert_not_called()
        # staff may confirm any membership (still verified with the provider in the service)
        mgr.return_value.service.confirm_payment_and_activate = AsyncMock(return_value={"status": "pending"})
        await confirm_payment_and_activate("m1", _req(STAFF), mock_db)


# ---- shared membership rule + DB-claimed jobs


async def test_membership_row_is_active_rule():
    from src.modules.membership.active import membership_row_is_active

    row = {"status": "active", "start_date": date(2026, 1, 1), "end_date": date(2026, 12, 31)}
    assert membership_row_is_active(row, date(2026, 6, 1))
    assert membership_row_is_active(row, date(2026, 12, 31))
    assert not membership_row_is_active(row, date(2027, 1, 1))  # lapsed
    assert not membership_row_is_active(row, date(2025, 12, 31))  # not started
    assert not membership_row_is_active({**row, "status": "expired"}, date(2026, 6, 1))
    assert not membership_row_is_active({**row, "end_date": None}, date(2026, 6, 1))
    # register marks for a paid-up year count too, inside their dates
    assert membership_row_is_active({**row, "status": "New"}, date(2026, 6, 1))
    assert membership_row_is_active({**row, "status": "paid"}, date(2026, 6, 1))
    assert not membership_row_is_active({**row, "status": "paid"}, date(2027, 1, 1))
    assert not membership_row_is_active({**row, "status": "unpaid"}, date(2026, 6, 1))


async def test_club_today_uses_lagos():
    from datetime import datetime, timezone
    from src.modules.membership.active import club_today

    # 23:30 UTC on Dec 31 is already Jan 1 in Lagos (UTC+1)
    assert club_today(datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc)) == date(2027, 1, 1)


async def test_is_active_member_query_uses_dates(mock_db):
    from src.modules.membership.active import is_active_member

    mock_db.select = AsyncMock(return_value=[{"id": "m1"}])
    assert await is_active_member(mock_db, "a1", date(2026, 5, 5))
    query, params = mock_db.select.call_args.args
    assert "start_date <= $2::date" in query and "end_date >= $2::date" in query
    assert params == ("a1", date(2026, 5, 5))


async def test_daily_expiry_sweep_runs_once_per_day(mock_db):
    from src.modules.membership.active import run_daily_expiry_sweep

    mock_db.select = AsyncMock(side_effect=[[{"job_name": "x"}], [{"id": 1}, {"id": 2}], [{"id": 3}]])
    first = await run_daily_expiry_sweep(mock_db, date(2026, 10, 10))
    assert first == {"claimed": True, "expired": 2, "abandoned": 1, "date": "2026-10-10"}
    sweep_query = mock_db.select.call_args_list[1].args[0]
    assert "SET status = 'expired'" in sweep_query and "end_date < $1::date" in sweep_query
    # Unpaid checkouts older than a week are removed, never paid ones.
    abandoned_query = mock_db.select.call_args_list[2].args[0]
    assert "DELETE FROM account_memberships" in abandoned_query and "'pending'" in abandoned_query
    assert "NOT EXISTS" in abandoned_query

    mock_db.select = AsyncMock(return_value=[])  # another worker already claimed today
    second = await run_daily_expiry_sweep(mock_db, date(2026, 10, 10))
    assert second["claimed"] is False
    assert mock_db.select.await_count == 1


async def test_expiry_reminders_claimed_in_db_not_redis(mock_db):
    from src.modules.membership.active import club_today

    manager = MembershipManager(mock_db)
    end = club_today() + timedelta(days=7)
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "m1", "account_id": "a1", "end_date": end, "auto_renewal": False, "plan_name": "x"}],
        [{"job_name": "membership_expiry_reminder"}],  # claimed by us
    ])
    manager.service.notification_service.publish_user_notification = AsyncMock()
    with patch.dict("os.environ", {"MEMBERSHIP_EXPIRY_REMINDER_DAYS": "30,7,1"}):
        result = await manager.service.send_membership_expiry_reminders()
    assert result["sent"] == 1
    claim_query = mock_db.select.call_args.args[0]
    assert "scheduled_job_runs" in claim_query

    # Another worker already claimed it -> nothing sent
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "m1", "account_id": "a1", "end_date": end, "auto_renewal": False, "plan_name": "x"}],
        [],
    ])
    manager.service.notification_service.publish_user_notification = AsyncMock()
    result = await manager.service.send_membership_expiry_reminders()
    assert result["sent"] == 0


async def test_soft_delete_cancels_reminders_sessions_and_tokens(mock_db):
    from src.modules.membership.repository import MembershipRepository

    mock_db.commit = AsyncMock()
    await MembershipRepository(mock_db).delete_account_related_data("a1", hard_delete=False)
    queries = " ".join(c.args[0] for c in mock_db.commit.call_args_list)
    assert "UPDATE booking_reminders SET status = 'cancelled'" in queries
    assert "UPDATE sessions SET status = 'revoked'" in queries
    assert "UPDATE device_tokens SET is_active = false" in queries


# ---- payment failure events vs memberships (services/payment.py membership branch)


def _payment_select(memberships):
    calls = {"n": 0}

    async def _select(query, params=None, *a, **k):
        calls["n"] += 1
        if "FROM account_memberships" in query:
            return memberships
        return []

    return _select


@pytest.mark.parametrize("current", ["active", "paid"])
@pytest.mark.parametrize("event", ["failed", "cancelled", "abandoned"])
async def test_payment_failure_never_downgrades_active_membership(mock_db, current, event):
    from src.services.payment import Payment

    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=_payment_select(
        [{"id": "m1", "status": current, "account_id": "a1", "end_date": None}]
    ))
    payment.update_data = AsyncMock()
    payment.flag_payment_for_review = AsyncMock()
    with patch("src.services.notification.NotificationService") as notif:
        notif.return_value.publish_user_notification = AsyncMock()
        await payment._update_related_records_after_payment("p1", event)
    payment.update_data.assert_not_awaited()
    payment.flag_payment_for_review.assert_not_awaited()
    notif.return_value.publish_user_notification.assert_not_awaited()


async def test_reversed_payment_on_active_membership_flags_staff_review(mock_db):
    from src.services.payment import Payment

    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=_payment_select(
        [{"id": "m1", "status": "active", "account_id": "a1", "end_date": None}]
    ))
    payment.update_data = AsyncMock()
    payment.flag_payment_for_review = AsyncMock()
    await payment._update_related_records_after_payment("p1", "reversed")
    payment.update_data.assert_not_awaited()
    payment.flag_payment_for_review.assert_awaited_once()
    assert payment.flag_payment_for_review.await_args.kwargs["context"] == {"membership_id": "m1"}


async def test_payment_failure_on_pending_membership_only_notifies(mock_db):
    from src.services.payment import Payment

    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=_payment_select(
        [{"id": "m1", "status": "pending", "account_id": "a1", "end_date": None}]
    ))
    payment.update_data = AsyncMock()
    with patch("src.services.notification.NotificationService") as notif:
        notif.return_value.publish_user_notification = AsyncMock()
        await payment._update_related_records_after_payment("p1", "failed")
    payment.update_data.assert_not_awaited()
    notif.return_value.publish_user_notification.assert_awaited_once()


# --- Paystack plan amounts: naira in, kobo converted exactly once -------------

@pytest.mark.asyncio
async def test_create_membership_plan_registers_paystack_plan_in_naira(mock_db):
    """create_plan() converts to kobo itself; the manager must pass naira.
    (Previously the manager pre-multiplied by 100, registering a N50,000 plan
    on Paystack at N5,000,000.)"""
    from src.services.payment import PaystackService

    manager = MembershipManager(mock_db)
    sent = {}

    async def fake_make_request(self, endpoint, method="POST", payload=None, error_message=""):
        sent.update(payload or {})
        return {"plan_code": "PLN_x"}

    manager.create_data = AsyncMock(return_value={"id": "plan-1", "paystack_plan_code": "PLN_x"})
    with patch.object(PaystackService, "make_request", fake_make_request):
        await manager.create_membership_plan(
            {
                "membership_type": "individual",
                "plan_name": "Annual",
                "duration_months": 12,
                "base_price": 50000,
                "recurring_fee": 35000,
            }
        )
    assert sent["amount"] == 3_500_000  # N35,000 in kobo


@pytest.mark.asyncio
async def test_sync_paystack_plan_registers_plan_in_naira(mock_db):
    from src.services.payment import PaystackService

    service = MembershipService(mock_db)
    sent = {}

    async def fake_make_request(self, endpoint, method="POST", payload=None, error_message=""):
        sent.update(payload or {})
        return {"plan_code": "PLN_y"}

    service.get_data = AsyncMock(
        return_value={"data": [{"id": "p1", "plan_name": "Annual", "base_price": 50000, "recurring_fee": None}]}
    )
    service.update_data = AsyncMock(return_value={})
    with patch.object(PaystackService, "make_request", fake_make_request):
        result = await service.sync_paystack_plan("p1")
    assert result == {"plan_code": "PLN_y"}
    assert sent["amount"] == 5_000_000  # N50,000 in kobo


# --- update_account_membership addressed by membership id ---------------------

def _tx_db(mock_db):
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=False)
    mock_db.transaction = Mock(return_value=tx)
    return mock_db


@pytest.mark.asyncio
async def test_update_membership_by_id_updates_that_row_in_place(mock_db):
    """PUT /account-memberships/{id}/ {"status": "active"} must update row {id}
    (keeping its own period), not insert a second membership row."""
    service = MembershipService(_tx_db(mock_db))
    row = {
        "id": "mem-1",
        "account_id": "acc-1",
        "membership_plan_id": "plan-1",
        "status": "pending",
        "start_date": date(2026, 10, 11),
        "end_date": date(2026, 12, 31),
    }
    service.repository.record_exists = AsyncMock(return_value=True)
    service.repository.get_data = AsyncMock(return_value=row)
    service.repository.find_membership_history = AsyncMock(return_value=None)
    service.repository.get_memberships_by_year = AsyncMock(return_value=[{"id": "mem-1"}])
    service._assert_no_active_overlap = AsyncMock()
    service.update_data = AsyncMock(return_value={**row, "status": "active"})
    service.create_data = AsyncMock()

    result = await service.update_account_membership("mem-1", {"status": "active"}, year=2026)

    service.create_data.assert_not_called()
    service.update_data.assert_awaited_once_with(
        "account_memberships", "mem-1", {"status": "active"}
    )
    # Overlap check runs against the row's real period, excluding itself.
    args, kwargs = service._assert_no_active_overlap.call_args
    assert args == ("acc-1", date(2026, 10, 11), date(2026, 12, 31))
    assert kwargs == {"exclude_id": "mem-1"}
    assert result == [{**row, "status": "active"}]


@pytest.mark.asyncio
async def test_update_membership_by_id_keeps_explicit_dates(mock_db):
    service = MembershipService(_tx_db(mock_db))
    row = {
        "id": "mem-1",
        "account_id": "acc-1",
        "membership_plan_id": "plan-1",
        "status": "active",
        "start_date": date(2026, 1, 1),
        "end_date": date(2026, 12, 31),
    }
    service.repository.record_exists = AsyncMock(return_value=True)
    service.repository.get_data = AsyncMock(return_value=row)
    service.repository.find_membership_history = AsyncMock(return_value=None)
    service._assert_no_active_overlap = AsyncMock()
    service.update_data = AsyncMock(return_value=row)
    service.create_data = AsyncMock()

    await service.update_account_membership(
        "mem-1", {"end_date": "2026-06-30"}, year=2026
    )
    service.create_data.assert_not_called()
    _, _, update = service.update_data.call_args.args
    assert update["end_date"] == date(2026, 6, 30)
    assert "start_date" not in update  # not sent: row keeps its own start


@pytest.mark.asyncio
async def test_update_by_id_different_year_inserts_that_year(mock_db):
    """Admin list passes the latest row's id + the year picked in the dialog.
    When that year isn't the row's year and no row exists for it, create the
    requested year -- don't rewrite the addressed row (the 'paid stays
    Unpaid' bug)."""
    service = MembershipService(_tx_db(mock_db))
    row = {
        "id": "mem-2025",
        "account_id": "acc-1",
        "membership_plan_id": "plan-1",
        "status": "active",
        "start_date": date(2025, 1, 1),
        "end_date": date(2025, 12, 31),
    }
    service.repository.record_exists = AsyncMock(return_value=True)
    service.repository.get_data = AsyncMock(return_value=row)
    service.repository.find_membership_history = AsyncMock(return_value=None)
    service.repository.get_memberships_by_year = AsyncMock(return_value=[])
    service._adopt_or_issue_membership_number = AsyncMock(return_value="TYB/X")
    service._assert_no_active_overlap = AsyncMock()
    service.update_data = AsyncMock()
    service.create_data = AsyncMock(return_value={"id": "mem-2026", "status": "paid"})

    await service.update_account_membership(
        "mem-2025", {"status": "paid", "membership_plan_id": "plan-1"}, year=2026
    )

    # The 2025 row is untouched; a 2026 row is created.
    service.update_data.assert_not_called()
    created = service.create_data.call_args.args[1]
    assert created["status"] == "paid"
    assert created["start_date"] == date(2026, 1, 1)
    assert created["end_date"] == date(2026, 12, 31)


@pytest.mark.asyncio
async def test_update_by_id_different_year_updates_that_years_row(mock_db):
    """Same, but the requested year already has a row: update that row's
    status and leave its period alone."""
    service = MembershipService(_tx_db(mock_db))
    row = {
        "id": "mem-2025",
        "account_id": "acc-1",
        "membership_plan_id": "plan-1",
        "status": "active",
        "start_date": date(2025, 1, 1),
        "end_date": date(2025, 12, 31),
    }
    service.repository.record_exists = AsyncMock(return_value=True)
    service.repository.get_data = AsyncMock(return_value=row)
    service.repository.find_membership_history = AsyncMock(return_value=None)
    service.repository.get_memberships_by_year = AsyncMock(return_value=[{"id": "mem-2026"}])
    service._assert_no_active_overlap = AsyncMock()
    service.update_data = AsyncMock(return_value={"id": "mem-2026", "status": "paid"})
    service.create_data = AsyncMock()

    await service.update_account_membership(
        "mem-2025", {"status": "paid", "membership_plan_id": "plan-1"}, year=2026
    )

    service.create_data.assert_not_called()
    table, row_id, update = service.update_data.call_args.args
    assert (table, row_id) == ("account_memberships", "mem-2026")
    assert update["status"] == "paid"
    assert "start_date" not in update  # 2026 row keeps its own period


def test_public_payloads_never_carry_membership_ids():
    from src.modules.membership.util import drop_member_ids, scrub_public_pii

    row = {"first_name": "A", "tybid": "K030", "membership_number": "TYB/K030", "player": {"tybid": "K030", "handicap": 9}}
    for scrub in (drop_member_ids, scrub_public_pii):
        out = scrub(row)
        assert "tybid" not in out and "membership_number" not in out and "tybid" not in out["player"]
        assert out["player"]["handicap"] == 9


async def test_starting_a_checkout_does_not_make_anyone_a_member(mock_db):
    """An unpaid checkout row gets a placeholder number; the account gets no
    TYBID / membership number until the payment succeeds."""
    from src.modules.membership.period import PENDING_MEMBERSHIP_NUMBER, create_pending_membership

    queries = []

    async def select(query, params=None):
        queries.append((query, params))
        if "FROM accounts WHERE id" in query:
            return [{"membership_number": None, "tybid": None}]
        if "INSERT INTO account_memberships" in query:
            return [{"id": "m1"}]
        return []

    mock_db.select = AsyncMock(side_effect=select)
    await create_pending_membership(
        mock_db, account_id="a1", membership_plan_id="p1", year=2027, today=date(2026, 11, 2)
    )
    assert not any("UPDATE accounts" in q for q, _ in queries)
    insert_params = next(p for q, p in queries if "INSERT INTO account_memberships" in q)
    assert PENDING_MEMBERSHIP_NUMBER in insert_params


@pytest.mark.asyncio
async def test_delete_history_refuses_to_delete_every_year(mock_db):
    manager = MembershipManager(mock_db)
    manager.service.repository.get_data = AsyncMock(return_value={"account_id": "acct-1"})
    manager.service.repository.delete_memberships_by_year = AsyncMock()
    mock_db.select = AsyncMock(return_value=[])  # no year would be left

    with pytest.raises(Exception, match="every year"):
        await manager.service.delete_account_membership_history("m-1", [2022, 2023, 2024])
    manager.service.repository.delete_memberships_by_year.assert_not_called()
