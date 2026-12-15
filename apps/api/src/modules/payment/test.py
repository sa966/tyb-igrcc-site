"""
Tests for payment module.
"""
import pytest
from unittest.mock import AsyncMock, Mock, patch
from decimal import Decimal

from src.services.payment import Payment
from src.modules.payment.manager import PaymentAccountManager
from src.modules.payment.repository import PaymentRepository
from src.utils.qr_code import build_payment_qr_payload, generate_payment_qr_code
from oguild.response import Error


pytestmark = pytest.mark.asyncio


async def test_delete_payment_allocations_uses_database_commit(mock_db):
    repo = PaymentRepository(mock_db)
    mock_db.commit = AsyncMock(return_value=None)

    await repo.delete_payment_allocations("pay1")

    mock_db.commit.assert_awaited_once_with(
        "DELETE FROM payment_account_allocations WHERE payment_id = $1",
        ("pay1",),
    )


async def test_resolve_deeplink_uses_default_when_database_map_is_missing(mock_db):
    payment_manager = Payment(mock_db)
    payment_manager.get_payment_status_by_reference = AsyncMock(
        return_value={
            "payment": {
                "status": "processing",
                "metadata": {
                    "tee_time_id": "tee-1",
                    "booking_type": "tee_time",
                },
            }
        }
    )

    with patch(
        "src.services.payment.settings_service.get_general_settings",
        new_callable=AsyncMock,
        return_value={},
    ):
        target = await payment_manager.resolve_deeplink_target(
            "PAY_TEST",
            flow="tee_time_payment",
        )

    assert target.startswith(
        "tybgolf://payment-callback?deeplink=%2Fbooking&"
    )
    assert "reference=PAY_TEST" in target
    assert "flow=tee_time_payment" in target
    assert "teeTimeId=tee-1" in target


async def test_resolve_deeplink_decodes_string_metadata(mock_db):
    payment_manager = Payment(mock_db)
    payment_manager.get_payment_status_by_reference = AsyncMock(
        return_value={
            "payment": {
                "status": "success",
                "metadata": '"{\\"tournament_id\\": \\"tournament-1\\"}"',
            }
        }
    )

    with patch(
        "src.services.payment.settings_service.get_general_settings",
        new_callable=AsyncMock,
        return_value={"deeplinks": {}},
    ):
        target = await payment_manager.resolve_deeplink_target(
            "PAY_TEST",
            flow="tournament_payment",
        )

    assert target.startswith(
        "tybgolf://payment-callback?deeplink=%2Ftournaments&"
    )
    assert "tournamentId=tournament-1" in target


async def test_build_payment_qr_payload_includes_structured_ids():
    payload = build_payment_qr_payload(
        payment_id="pay-1",
        payment_reference="REF-1",
        payment_type="tee_time",
        related_id="booking-1",
        amount=5000.0,
        metadata={
            "booking_id": "booking-1",
            "tee_time_id": "tee-1",
            "account_id": "acc-1",
        },
        verification_url="https://example.com/payments/REF-1",
    )

    assert payload["payment_id"] == "pay-1"
    assert payload["payment_reference"] == "REF-1"
    assert payload["booking_id"] == "booking-1"
    assert payload["tee_time_id"] == "tee-1"
    assert payload["account_id"] == "acc-1"
    assert payload["verification_url"] == "https://example.com/payments/REF-1"


async def test_generate_payment_qr_code_uses_raw_reference():
    with patch("src.utils.qr_code.qrcode.QRCode") as mock_qr_class:
        mock_qr = Mock()
        mock_qr.make_image.return_value = Mock(
            save=Mock(return_value=None)
        )
        mock_qr_class.return_value = mock_qr

        with patch("src.utils.qr_code.io.BytesIO") as mock_bytes_io:
            buffer = Mock()
            buffer.read.return_value = b"png-bytes"
            buffer.seek.return_value = None
            mock_bytes_io.return_value = buffer

            result = generate_payment_qr_code(
                payment_id="pay-1",
                payment_reference="REF-1",
                payment_type="tee_time",
                related_id="booking-1",
                amount=5000.0,
                metadata={"booking_id": "booking-1"},
                verification_url="https://example.com/payments/REF-1",
            )

    mock_qr.add_data.assert_called_once_with("REF-1")
    assert result == "data:image/png;base64,cG5nLWJ5dGVz"


async def test_normalize_scanned_payment_reference_accepts_json_and_url():
    assert (
        Payment._normalize_scanned_payment_reference(
            '{"payment_reference":"REF-JSON","payment_type":"tee_time"}'
        )
        == "REF-JSON"
    )
    assert (
        Payment._normalize_scanned_payment_reference(
            "https://example.com/api/v1/payments/verify/REF-URL/?status=success"
        )
        == "REF-URL"
    )


async def test_create_payment_intent_success(mock_db, sample_account_id):
    payment_manager = Payment(mock_db)
    payment_data = {
        "amount": Decimal("100.00"),
        "currency": "NGN",
        "account_id": sample_account_id,
        "reference": "ref-123",
    }
    # Create proper async context manager for transaction
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    # Mock database operations - get_data returns empty (gateway doesn't exist), then create_data for gateway and payment
    async def mock_get_data(table, filters=None, **kwargs):
        return {"data": []}
    async def mock_create_data(table, data):
        if table == "payment_gateways":
            return {"id": "gw1", "name": "paystack"}
        elif table == "payments":
            return {"id": "p1", **data}
        return data
    with patch.object(payment_manager, "get_data", side_effect=mock_get_data):
        with patch.object(payment_manager, "create_data", side_effect=mock_create_data):
            with patch.object(payment_manager, "update_data", return_value=True):
                # Mock PaystackService's http_service.post_json
                with patch.object(payment_manager.paystack.http_service, "post_json", return_value={
                    "status": True,
                    "data": {
                        "authorization_url": "https://paystack.com/checkout/xxx",
                        "access_code": "abc123",
                        "reference": "ref-123"
                    }
                }):
                    result = await payment_manager.initialize_payment(
                        amount=float(payment_data["amount"]),
                        email="test@example.com",
                        currency=payment_data["currency"]
                    )
                    assert result
                    assert "payment_id" in result
                    assert "authorization_url" in result


async def test_allocate_payment_percentage_not_100(mock_db):
    mgr = PaymentAccountManager(mock_db)
    
    # Mock transaction
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    # Mock service.get_data (inherited helper) to return payment info
    mgr.service.get_data = AsyncMock(return_value={"id": "pay1", "amount": 100.0})
    mgr.service.repository.get_payment_account = AsyncMock(return_value=True) # Exists

    allocations = [
        {"payment_account_id": "acc-1", "allocation_percentage": 60.0},
        {"payment_account_id": "acc-2", "allocation_percentage": 30.0},
    ]

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await mgr.allocate_payment_to_accounts("pay1", allocations)
    assert exc_info.value.status_code == 400


async def test_allocate_payment_duplicate_account_ids(mock_db):
    mgr = PaymentAccountManager(mock_db)
    
    # Mock transaction
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    mgr.service.get_data = AsyncMock(return_value={"id": "pay1", "amount": 100.0})

    allocations = [
        {"payment_account_id": "acc-1", "allocation_percentage": 50.0},
        {"payment_account_id": "acc-1", "allocation_percentage": 50.0},
    ]

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await mgr.allocate_payment_to_accounts("pay1", allocations)
    assert exc_info.value.status_code == 400


async def test_allocate_payment_account_missing(mock_db):
    mgr = PaymentAccountManager(mock_db)
    
    # Mock transaction
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    mgr.service.get_data = AsyncMock(return_value={"id": "pay1", "amount": 100.0})
    mgr.service.repository.get_payment_account = AsyncMock(return_value=None) # Correctly simulate missing account via repository

    allocations = [
        {"payment_account_id": "acc-1", "allocation_percentage": 100.0},
    ]

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await mgr.allocate_payment_to_accounts("pay1", allocations)
    assert exc_info.value.status_code == 404


async def test_allocate_payment_success_rounding_and_total(mock_db):
    mgr = PaymentAccountManager(mock_db)
    
    # Mock transaction
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    mgr.service.get_data = AsyncMock(return_value={"id": "pay1", "amount": 100.0})
    mgr.service.repository.get_payment_account = AsyncMock(side_effect=lambda id: {"id": id})
    mgr.service.repository.delete_payment_allocations = AsyncMock()

    mgr.service.create_data = AsyncMock(
        side_effect=lambda table, data: data | {"id": f'alloc-{data["payment_account_id"]}'}
    )

    allocations = [
        {"payment_account_id": "acc-1", "allocation_percentage": 33.3},
        {"payment_account_id": "acc-2", "allocation_percentage": 33.3},
        {"payment_account_id": "acc-3", "allocation_percentage": 33.4},
    ]

    created = await mgr.allocate_payment_to_accounts("pay1", allocations)
    # Sum of allocation_amounts should equal payment amount (100.0)
    total = sum(a["allocation_amount"] for a in created)
    assert abs(total - 100.0) <= 0.01


async def test_delete_payment_account_prevents_when_allocations_exist(mock_db):
    mgr = PaymentAccountManager(mock_db)

    # Use valid UUID
    account_id = "123e4567-e89b-12d3-a456-426614174000"
    mgr.service.repository.get_payment_account = AsyncMock(return_value={"id": account_id})
    mgr.service.repository.count_payment_account_allocations = AsyncMock(return_value=2)

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await mgr.delete_payment_account(account_id, force=False)
    assert exc_info.value.status_code == 400


async def test_delete_payment_account_force_ignores_allocations(mock_db):
    mgr = PaymentAccountManager(mock_db)

    # Use valid UUID
    account_id = "123e4567-e89b-12d3-a456-426614174000"
    mgr.service.repository.get_payment_account = AsyncMock(return_value={"id": account_id})
    mgr.service.repository.count_payment_account_allocations = AsyncMock(return_value=2)
    # Mock delete_data on service (inherited)
    mgr.service.delete_data = AsyncMock(return_value=True)

    result = await mgr.delete_payment_account(account_id, force=True)
    assert result["deleted"] is True


async def test_delete_payment_account_deactivates_paystack_subaccount(mock_db):
    mgr = PaymentAccountManager(mock_db)

    account_id = "123e4567-e89b-12d3-a456-426614174000"
    mgr.service.repository.get_payment_account = AsyncMock(
        return_value={
            "id": account_id,
            "paystack_subaccount_code": "ACCT_test",
        }
    )
    mgr.service.repository.count_payment_account_allocations = AsyncMock(return_value=0)
    mgr.service.paystack.update_subaccount = AsyncMock(return_value={"active": False})
    mgr.service.delete_data = AsyncMock(return_value=True)

    result = await mgr.delete_payment_account(account_id)

    assert result["deleted"] is True
    mgr.service.paystack.update_subaccount.assert_awaited_once_with(
        "ACCT_test", active=False
    )
    mgr.service.delete_data.assert_awaited_once_with("payment_accounts", account_id)


async def test_get_payment_accounts_marks_sync_flag(mock_db):
    mgr = PaymentAccountManager(mock_db)

    # One account, should go through _check_paystack_sync_status
    # Mock repository directly to bypass get_data pagination issues
    mgr.service.repository.get_payment_accounts = AsyncMock(return_value=[{"id": "acc-1"}])
    mgr.service._check_paystack_sync_status = AsyncMock(return_value=True)

    result = await mgr.get_payment_accounts()
    assert isinstance(result, dict)
    assert "data" in result
    assert isinstance(result["data"], list)
    assert result["data"][0]["is_synced_to_paystack"] is True


async def test_create_or_update_split_rules_updates_existing_paginated_match(mock_db):
    mgr = PaymentAccountManager(mock_db)

    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    existing_rule = {
        "id": "rule-1",
        "payment_type_id": "ptype-1",
        "payment_account_id": "acc-1",
    }
    mgr.service.repository.get_data = AsyncMock(return_value={"data": [existing_rule]})
    mgr.service.repository.update_data = AsyncMock(return_value={"id": "rule-1"})
    mgr.service.repository.create_data = AsyncMock()
    # Mock get_payment_account to return an account with Paystack subaccount
    mgr.service.repository.get_payment_account = AsyncMock(
        return_value={
            "id": "acc-1",
            "paystack_subaccount_code": "ACCT_test",
            "is_active": True,
        }
    )
    # Mock Paystack create_split to return a split code
    mgr.service.paystack.create_split = AsyncMock(
        return_value={"split_code": "SPLIT_test"}
    )

    result = await mgr.create_or_update_split_rules(
        {
            "payment_type_id": "ptype-1",
            "allocations": [
                {
                    "payment_account_id": "acc-1",
                    "split_percentage": 100,
                }
            ],
        }
    )

    assert result["success"] is True
    assert mgr.service.repository.update_data.await_count >= 1
    # First call should update the rule data
    first_call_args = mgr.service.repository.update_data.await_args_list[0].args
    assert first_call_args[0] == "payment_account_split_rules"
    assert first_call_args[1] == "rule-1"
    mgr.service.repository.create_data.assert_not_awaited()


async def test_create_or_update_split_rules_rejects_invalid_total(mock_db):
    from fastapi import HTTPException

    mgr = PaymentAccountManager(mock_db)

    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    mgr.service.repository.get_payment_Type = AsyncMock(
        return_value={"id": "ptype-1", "is_active": True}
    )
    mgr.service.repository.get_payment_account = AsyncMock(
        return_value={"id": "acc-1", "is_active": True}
    )

    with pytest.raises(HTTPException) as exc_info:
        await mgr.create_or_update_split_rules(
            {
                "payment_type_id": "ptype-1",
                "allocations": [
                    {"payment_account_id": "acc-1", "split_percentage": 30},
                ],
            }
        )

    assert "must equal 100" in str(exc_info.value.detail)


async def test_create_or_update_split_rules_replaces_stale_rules(mock_db):
    mgr = PaymentAccountManager(mock_db)

    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)

    existing_rule = {
        "id": "rule-old",
        "payment_type_id": "ptype-1",
        "payment_account_id": "acc-old",
        "split_percentage": 100,
    }
    created_rule = {
        "id": "rule-new",
        "payment_type_id": "ptype-1",
        "payment_account_id": "acc-new",
        "split_percentage": 100,
    }

    mgr.service.repository.get_payment_Type = AsyncMock(
        return_value={"id": "ptype-1", "is_active": True}
    )
    mgr.service.repository.get_payment_account = AsyncMock(
        return_value={"id": "acc-new", "is_active": True}
    )
    mgr.service.repository.get_split_rules = AsyncMock(return_value=[existing_rule])
    mgr.service.repository.check_duplicate_split_rule = AsyncMock(return_value=None)
    mgr.service.repository.delete_data = AsyncMock(return_value=True)
    mgr.service.repository.create_data = AsyncMock(return_value=created_rule)
    mgr.service.repository.update_data = AsyncMock()
    mgr.service._sync_paystack_split_for_rules = AsyncMock(return_value=None)

    result = await mgr.create_or_update_split_rules(
        {
            "payment_type_id": "ptype-1",
            "allocations": [
                {"payment_account_id": "acc-new", "split_percentage": 100},
            ],
        }
    )

    assert result["success"] is True
    mgr.service.repository.delete_data.assert_awaited_once_with(
        "payment_account_split_rules", "rule-old"
    )
    mgr.service.repository.create_data.assert_awaited_once()


async def test_delete_split_rule_rejects_invalid_remaining_total(mock_db):
    from fastapi import HTTPException

    mgr = PaymentAccountManager(mock_db)
    rule = {
        "id": "rule-1",
        "payment_type_id": "ptype-1",
        "payment_account_id": "acc-1",
        "split_percentage": 70,
        "is_active": True,
    }
    remaining_rule = {
        "id": "rule-2",
        "payment_type_id": "ptype-1",
        "payment_account_id": "acc-2",
        "split_percentage": 30,
        "is_active": True,
    }
    mgr.service.repository.get_split_rule = AsyncMock(return_value=rule)
    mgr.service.repository.get_split_rules = AsyncMock(
        return_value=[rule, remaining_rule]
    )
    mgr.service.delete_data = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await mgr.delete_split_rule("rule-1")

    assert "must total 100" in str(exc_info.value.detail)
    mgr.service.delete_data.assert_not_awaited()


async def test_update_split_rule_rejects_multiple_active_primary_rules(mock_db):
    from fastapi import HTTPException

    mgr = PaymentAccountManager(mock_db)
    rule = {
        "id": "rule-1",
        "payment_type_id": "ptype-1",
        "payment_account_id": "acc-1",
        "split_percentage": 70,
        "is_active": True,
        "is_primary": False,
    }
    other_rule = {
        "id": "rule-2",
        "payment_type_id": "ptype-1",
        "payment_account_id": "acc-2",
        "split_percentage": 30,
        "is_active": True,
        "is_primary": True,
    }
    mgr.service.repository.get_split_rule = AsyncMock(return_value=rule)
    mgr.service.repository.get_split_rules = AsyncMock(return_value=[rule, other_rule])
    mgr.service.repository.update_data = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await mgr.update_split_rule("rule-1", {"is_primary": True})

    assert "exactly one primary" in str(exc_info.value.detail)
    mgr.service.repository.update_data.assert_not_awaited()


async def test_get_default_allocations_rejects_invalid_active_total(mock_db):
    from fastapi import HTTPException

    mgr = PaymentAccountManager(mock_db)
    mgr.service.get_split_rules = AsyncMock(
        return_value=[
            {
                "payment_account_id": "acc-1",
                "split_percentage": 100,
                "is_active": True,
                "is_primary": True,
            },
            {
                "payment_account_id": "acc-2",
                "split_percentage": 30,
                "is_active": True,
                "is_primary": False,
            },
        ]
    )

    with pytest.raises(HTTPException) as exc_info:
        await mgr.get_default_allocations_for_payment_type("ptype-1")

    assert "must total 100" in str(exc_info.value.detail)


# Router endpoint tests
async def test_get_banks_endpoint_smoke(mock_db):
    from src.modules.payment.router import get_banks
    with patch("src.modules.payment.router.PaystackService") as mock_paystack:
        mock_instance = Mock()
        mock_instance.get_banks = AsyncMock(return_value=[{"name": "Bank 1", "code": "001"}])
        mock_paystack.return_value = mock_instance
        result = await get_banks("nigeria", False, None)
        assert result is not None


async def test_get_banks_endpoint_with_search(mock_db):
    from src.modules.payment.router import get_banks
    with patch("src.modules.payment.router.PaystackService") as mock_paystack:
        mock_instance = Mock()
        mock_instance.get_banks = AsyncMock(return_value=[{"name": "GTB", "code": "058"}])
        mock_paystack.return_value = mock_instance
        result = await get_banks("nigeria", False, "GTB")
        assert result is not None


async def test_get_account_statements_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import get_account_statements
    mock_request.query_params = {}
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.get_account_statements = AsyncMock(return_value={"revenue": 1000})
        result = await get_account_statements(mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_get_account_statements_endpoint_unauthorized(mock_db, mock_request):
    from src.modules.payment.router import get_account_statements
    from fastapi import HTTPException
    mock_request.query_params = {}
    mock_current_user = {"sub": "user1", "account_type": "golfer"}
    with pytest.raises(HTTPException) as exc_info:
        await get_account_statements(mock_request, mock_db, mock_current_user)
    assert exc_info.value.status_code == 403


async def test_verify_payment_endpoint_smoke(mock_db):
    from src.modules.payment.router import verify_payment
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_instance = Mock()
        mock_instance.verify_payment = AsyncMock(return_value={"status": "success"})
        mock_payment.return_value = mock_instance
        result = await verify_payment("ref-123", mock_db, mock_db, {"sub": "admin1", "account_type": "admin"})
        assert result is not None


async def test_get_payment_status_endpoint_smoke(mock_db):
    from src.modules.payment.router import get_payment_status
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_instance = Mock()
        mock_instance.get_payment_status = AsyncMock(return_value={"status": "success", "amount": 100})
        mock_payment.return_value = mock_instance
        result = await get_payment_status("payment-123", mock_db, {"sub": "admin1", "account_type": "staff"})
        assert result is not None


async def test_get_payment_status_by_reference_endpoint_smoke(mock_db):
    from src.modules.payment.router import get_payment_status_by_reference
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_instance = Mock()
        mock_instance.get_payment_status_by_reference = AsyncMock(return_value={"status": "success"})
        mock_payment.return_value = mock_instance
        result = await get_payment_status_by_reference("ref-123", mock_db, {"sub": "admin1", "account_type": "admin"})
        assert result is not None


async def test_payment_webhook_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import payment_webhook
    mock_request.json = AsyncMock(return_value={"event": "charge.success", "data": {"reference": "ref-123"}})
    mock_request.body = AsyncMock(return_value=b'{"event":"charge.success","data":{"reference":"ref-123"}}')
    mock_request.headers = {"x-paystack-signature": "valid-signature"}
    with patch("src.modules.payment.router.PaystackService") as mock_paystack:
        mock_paystack.return_value.verify_webhook_signature = Mock(return_value=True)
        with patch("src.modules.payment.router.Payment") as mock_payment:
            mock_instance = Mock()
            mock_instance.process_webhook = AsyncMock(return_value=True)
            mock_payment.return_value = mock_instance
            result = await payment_webhook(mock_request, mock_db)
            assert result is not None


async def test_payment_webhook_endpoint_invalid_signature(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.payment.router import payment_webhook
    mock_request.body = AsyncMock(return_value=b"{}")
    mock_request.headers = {"x-paystack-signature": "bad-signature"}
    mock_request.json = AsyncMock(return_value={"event": "charge.success", "data": {"reference": "ref-123"}})
    with patch("src.modules.payment.router.PaystackService") as mock_paystack:
        mock_paystack.return_value.verify_webhook_signature = Mock(return_value=False)
        with pytest.raises(HTTPException) as exc_info:
            await payment_webhook(mock_request, mock_db)
        assert exc_info.value.status_code == 401


async def test_payment_webhook_endpoint_invalid_signature_fallback(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.payment.router import payment_webhook

    mock_request.body = AsyncMock(return_value=b"{}")
    mock_request.headers = {"x-paystack-signature": "bad-signature"}
    mock_request.json = AsyncMock(return_value={"event": "charge.success", "data": {"reference": "ref-123"}})
    with patch("src.modules.payment.router.PaystackService") as mock_paystack:
        mock_paystack.return_value.verify_webhook_signature = Mock(return_value=False)
        with pytest.raises(HTTPException) as exc_info:
            await payment_webhook(mock_request, mock_db)
        assert exc_info.value.status_code == 401


async def test_payment_webhook_endpoint_missing_event(mock_db, mock_request):
    from src.modules.payment.router import payment_webhook
    mock_request.body = AsyncMock(return_value=b'{"data":{"reference":"ref-123"}}')
    mock_request.headers = {"x-paystack-signature": "valid-signature"}
    mock_request.json = AsyncMock(return_value={"data": {"reference": "ref-123"}})
    with patch("src.modules.payment.router.PaystackService") as mock_paystack:
        mock_paystack.return_value.verify_webhook_signature = Mock(return_value=True)
        with patch("src.modules.payment.router.Payment") as mock_payment:
            mock_instance = Mock()
            mock_payment.return_value = mock_instance
            result = await payment_webhook(mock_request, mock_db)
            assert result is not None


async def test_payment_webhook_endpoint_missing_signature(mock_db, mock_request):
    from fastapi import HTTPException
    from src.modules.payment.router import payment_webhook
    mock_request.body = AsyncMock(return_value=b"{}")
    mock_request.headers = {}
    mock_request.json = AsyncMock(return_value={"event": "charge.success", "data": {"reference": "ref-123"}})
    with patch("src.modules.payment.router.PaystackService") as mock_paystack:
        mock_paystack.return_value.verify_webhook_signature = Mock(return_value=False)
        with pytest.raises(HTTPException) as exc_info:
            await payment_webhook(mock_request, mock_db)
        assert exc_info.value.status_code == 401


async def test_refund_payment_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import refund_payment
    mock_request.json = AsyncMock(return_value={"amount": 50.0, "reason": "Customer request"})
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_instance = Mock()
        mock_instance.refund_payment = AsyncMock(return_value={"refund_id": "refund-123"})
        mock_payment.return_value = mock_instance
        result = await refund_payment(
            "payment-123", mock_request, mock_db, mock_current_user
        )
        assert result is not None


async def test_refund_payment_endpoint_unauthorized(mock_db, mock_request):
    # Confirms the fix for tyb-platform/AUDIT.md's payment-refund finding:
    # this endpoint previously had no permission check at all.
    from src.modules.payment.router import refund_payment
    from fastapi import HTTPException
    mock_request.json = AsyncMock(return_value={"amount": 50.0, "reason": "Customer request"})
    mock_current_user = {"sub": "user1", "account_type": "golfer"}
    with pytest.raises(HTTPException) as exc_info:
        await refund_payment("payment-123", mock_request, mock_db, mock_current_user)
    assert exc_info.value.status_code == 403


async def test_create_manual_payment_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import create_manual_payment
    mock_request.json = AsyncMock(return_value={
        "amount": 100.0,
        "payment_type_id": "type-123",
        "currency": "NGN",
        "method": "cash"
    })
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_instance = Mock()
        mock_instance.create_manual_payment = AsyncMock(return_value={"id": "payment-123"})
        mock_payment.return_value = mock_instance
        result = await create_manual_payment(mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_create_manual_payment_endpoint_unauthorized(mock_db, mock_request):
    from src.modules.payment.router import create_manual_payment
    from fastapi import HTTPException
    mock_request.json = AsyncMock(return_value={"amount": 100.0})
    mock_current_user = {"sub": "user1", "account_type": "golfer"}
    with pytest.raises(HTTPException) as exc_info:
        await create_manual_payment(mock_request, mock_db, mock_current_user)
    assert exc_info.value.status_code == 403


async def test_create_linked_manual_payment_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import create_linked_manual_payment

    mock_request.json = AsyncMock(
        return_value={
            "target_type": "tee_time_booking",
            "target_id": "booking-1",
            "amount": 1000.0,
            "method": "cash",
        }
    )
    mock_current_user = {"sub": "user1", "account_type": "starter"}
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_instance = Mock()
        mock_instance.create_manual_payment_entry = AsyncMock(
            return_value={"payment": {"payment_id": "payment-123"}}
        )
        mock_payment.return_value = mock_instance
        result = await create_linked_manual_payment(
            mock_request, mock_db, mock_current_user
        )
        assert result is not None


async def test_create_linked_manual_payment_endpoint_accepts_payment_for_and_tybid(
    mock_db, mock_request
):
    from src.modules.payment.router import create_linked_manual_payment

    mock_request.json = AsyncMock(
        return_value={
            "payment_for": "membership",
            "tybid": "JO/001",
            "membership_plan_id": "plan-1",
            "amount": 2500.0,
            "method": "cash",
        }
    )
    mock_current_user = {"sub": "user1", "account_type": "starter"}
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_instance = Mock()
        mock_instance.create_manual_payment_entry = AsyncMock(
            return_value={"payment": {"payment_id": "payment-123"}}
        )
        mock_payment.return_value = mock_instance
        result = await create_linked_manual_payment(
            mock_request, mock_db, mock_current_user
        )
        assert result is not None
        mock_instance.create_manual_payment_entry.assert_awaited_once()


async def test_create_payment_account_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import create_payment_account
    mock_request.json = AsyncMock(return_value={"account_name": "Main Account", "bank_name": "GTB"})
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.create_payment_account = AsyncMock(return_value={"id": "acc-123"})
        result = await create_payment_account(mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_get_payment_accounts_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import get_payment_accounts
    mock_request.query_params = {}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.get_payment_accounts = AsyncMock(return_value={"data": [], "meta": {}})
        result = await get_payment_accounts(mock_request, None, mock_db, {"sub": "u", "account_type": "admin"})
        assert result is not None


async def test_get_payment_accounts_endpoint_with_filter(mock_db, mock_request):
    from src.modules.payment.router import get_payment_accounts
    mock_request.query_params = {}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.get_payment_accounts = AsyncMock(return_value={"data": [], "meta": {}})
        result = await get_payment_accounts(mock_request, True, mock_db, {"sub": "u", "account_type": "staff"})
        assert result is not None


async def test_get_payment_account_endpoint_smoke(mock_db):
    from src.modules.payment.router import get_payment_account
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.get_payment_account = AsyncMock(return_value={"id": "acc-123", "account_name": "Main"})
        result = await get_payment_account("acc-123", mock_db, {"sub": "u", "account_type": "admin"})
        assert result is not None


async def test_update_payment_account_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import update_payment_account
    mock_request.json = AsyncMock(return_value={"account_name": "Updated Account"})
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.update_payment_account = AsyncMock(return_value={"id": "acc-123"})
        result = await update_payment_account("acc-123", mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_delete_payment_account_endpoint_smoke(mock_db):
    from src.modules.payment.router import delete_payment_account
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.delete_payment_account = AsyncMock(return_value={"status": "deleted"})
        result = await delete_payment_account("acc-123", False, mock_db, mock_current_user)
        assert result is not None


async def test_get_account_summary_endpoint_smoke(mock_db):
    from src.modules.payment.router import get_account_summary
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.get_account_summary = AsyncMock(return_value={"total_revenue": 1000})
        result = await get_account_summary("acc-123", None, None, mock_db, {"sub": "u", "account_type": "admin"})
        assert result is not None


async def test_sync_paystack_subaccount_endpoint_smoke(mock_db):
    from src.modules.payment.router import sync_paystack_subaccount
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.sync_paystack_subaccount = AsyncMock(return_value={"message": "Synced"})
        result = await sync_paystack_subaccount("acc-123", True, mock_db, mock_current_user)
        assert result is not None


async def test_allocate_payment_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import allocate_payment
    mock_request.json = AsyncMock(return_value={
        "allocations": [
            {"payment_account_id": "acc-1", "allocation_percentage": 50.0, "is_primary": True},
            {"payment_account_id": "acc-2", "allocation_percentage": 50.0, "is_primary": False}
        ]
    })
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.allocate_payment_to_accounts = AsyncMock(return_value={"allocated": True})
        result = await allocate_payment("payment-123", mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_allocate_payment_endpoint_missing_allocations(mock_db, mock_request):
    from src.modules.payment.router import allocate_payment
    from fastapi import HTTPException
    mock_request.json = AsyncMock(return_value={})
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with pytest.raises(HTTPException) as exc_info:
        await allocate_payment("payment-123", mock_request, mock_db, mock_current_user)
    assert exc_info.value.status_code == 400


async def test_get_payment_allocations_endpoint_smoke(mock_db):
    from src.modules.payment.router import get_payment_allocations
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.get_payment_allocations = AsyncMock(return_value=[])
        result = await get_payment_allocations("payment-123", mock_db, {"sub": "u", "account_type": "admin"})
        assert result is not None


async def test_get_split_rules_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import get_split_rules
    mock_request.query_params = {}
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.get_split_rules = AsyncMock(return_value=[])
        result = await get_split_rules(mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_create_or_update_split_rules_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import create_or_update_split_rules
    mock_request.json = AsyncMock(return_value={
        "payment_type_id": "type-123",
        "rules": [{"payment_account_id": "acc-1", "split_percentage": 100.0}]
    })
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.create_or_update_split_rules = AsyncMock(return_value={"message": "Created"})
        result = await create_or_update_split_rules(mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_update_split_rule_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import update_split_rule
    mock_request.json = AsyncMock(return_value={"split_percentage": 75.0})
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.update_split_rule = AsyncMock(return_value={"id": "rule-123"})
        result = await update_split_rule("rule-123", mock_request, mock_db, mock_current_user)
        assert result is not None


async def test_delete_split_rule_endpoint_smoke(mock_db):
    from src.modules.payment.router import delete_split_rule
    mock_current_user = {"sub": "user1", "account_type": "admin"}
    with patch("src.modules.payment.router.PaymentAccountManager") as mock_mgr:
        mock_mgr.return_value.delete_split_rule = AsyncMock(return_value={"status": "deleted"})
        result = await delete_split_rule("rule-123", mock_db, mock_current_user)
        assert result is not None


async def test_set_green_fee_override_endpoint_smoke(mock_db, mock_request):
    from src.modules.payment.router import set_green_fee_override

    mock_request.json = AsyncMock(return_value={"amount": 2500})
    mock_current_user = {"sub": "user1", "account_type": "admin"}

    with patch("src.modules.payment.router.settings_service") as mock_settings:
        mock_settings.set_payment_green_fee_override = AsyncMock(return_value={})
        with patch("src.core.auth.auth.require_permission"):
            result = await set_green_fee_override(
                "account-123",
                mock_request,
                mock_db,
                mock_current_user,
            )
            assert result is not None


async def test_delete_green_fee_override_endpoint_smoke(mock_db):
    from src.modules.payment.router import delete_green_fee_override

    mock_current_user = {"sub": "user1", "account_type": "admin"}

    with patch("src.modules.payment.router.settings_service") as mock_settings:
        mock_settings.set_payment_green_fee_override = AsyncMock(return_value={})
        with patch("src.core.auth.auth.require_permission"):
            result = await delete_green_fee_override(
                "account-123",
                mock_db,
                mock_current_user,
            )
            assert result is not None


# ---------------------------------------------------------------------------
# Audit fixes: confirmation, status normalisation, wallet, authorization
# ---------------------------------------------------------------------------

from fastapi import HTTPException  # noqa: E402


def _tx(mock_db):
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    return mock_db


def test_payment_status_normalisation():
    from src.services.payment import (
        is_payment_successful,
        normalize_payment_status,
        payment_status_for_wire,
    )

    for legacy in ("success", "completed", "SUCCESS", "paid"):
        assert normalize_payment_status(legacy) == "completed"
        assert is_payment_successful(legacy)
        assert payment_status_for_wire(legacy) == "success"
    assert normalize_payment_status("failed") == "failed"
    assert not is_payment_successful("refund_pending")


async def test_verify_payment_stores_canonical_status(mock_db):
    payment = Payment(_tx(mock_db))
    row = {"id": "p1", "reference": "r1", "status": "pending", "metadata": {}}
    mock_db.select = AsyncMock(return_value=[row])  # payment row lock
    stored = {**row, "status": "completed"}
    payment.get_data = AsyncMock(side_effect=[{"data": [row]}, {"data": [stored]}, {"data": [stored]}])
    payment.update_data = AsyncMock()
    payment._update_related_records_after_payment = AsyncMock()
    payment._sync_payment_allocations_from_paystack = AsyncMock()
    payment._generate_qr_code_for_payment = AsyncMock(return_value=None)
    payment._push_dashboard_refresh = AsyncMock()
    payment.enrich_references = AsyncMock(side_effect=lambda x: x)
    payment.paystack.verify_transaction = AsyncMock(return_value={"status": "success", "gateway_response": {}, "paid_at": None})

    result = await payment.verify_payment("r1")
    assert payment.update_data.await_args.args[2]["status"] == "completed"
    assert payment._update_related_records_after_payment.await_args.args[1] == "completed"
    assert result["status"] == "success"  # wire value the app polls for


async def test_verify_payment_does_not_resurrect_refund_pending(mock_db):
    payment = Payment(mock_db)
    row = {"id": "p1", "reference": "r1", "status": "refund_pending"}
    payment.get_data = AsyncMock(return_value={"data": [row]})
    payment.enrich_references = AsyncMock(side_effect=lambda x: x)
    payment.paystack.verify_transaction = AsyncMock()
    payment.update_data = AsyncMock()
    result = await payment.verify_payment("r1")
    assert result["status"] == "refund_pending"
    payment.paystack.verify_transaction.assert_not_awaited()
    payment.update_data.assert_not_awaited()


async def test_update_related_success_delegates_to_locked_finalize(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "b1", "booking_status": "pending"}],  # bookings for payment
        [],  # memberships
        [],  # round participants
    ])
    with patch("src.modules.tee_time.service.TeeTimeService") as svc, patch(
        "src.services.notification.NotificationService"
    ) as notif:
        svc.return_value.finalize_paid_booking = AsyncMock(return_value={"outcome": "refund_pending"})
        notif.return_value.publish_user_notification = AsyncMock()
        await payment._update_related_records_after_payment("p1", "completed", "QR", {"reference": "r1"})
    svc.return_value.finalize_paid_booking.assert_awaited_once_with("b1", payment_id="p1", qr_code="QR")
    # refund_pending: no "booking confirmed" message to the golfer
    notif.return_value.publish_user_notification.assert_not_awaited()


async def test_update_related_failure_never_downgrades_confirmed_booking(mock_db):
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[[{"id": "b1", "booking_status": "confirmed"}], [], []])
    payment.update_data = AsyncMock()
    payment.flag_payment_for_review = AsyncMock()
    await payment._update_related_records_after_payment("p1", "failed", None, {})
    payment.update_data.assert_not_awaited()
    payment.flag_payment_for_review.assert_not_awaited()


async def test_update_related_reversed_flags_confirmed_booking_for_review(mock_db):
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[[{"id": "b1", "booking_status": "success"}], [], []])
    payment.update_data = AsyncMock()
    payment.flag_payment_for_review = AsyncMock()
    await payment._update_related_records_after_payment("p1", "reversed", None, {})
    payment.update_data.assert_not_awaited()
    payment.flag_payment_for_review.assert_awaited_once()
    assert payment.flag_payment_for_review.await_args.kwargs["context"] == {"booking_id": "b1"}


async def test_webhook_charge_failed_ignored_for_completed_payment(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [],  # advisory lock
        [{"id": "p1", "reference": "r1", "status": "completed", "gateway_id": "g1"}],
        [],  # existing webhook
        [{"id": "w1"}],  # webhook insert
    ])
    payment.get_data = AsyncMock(return_value={"data": [{"id": "g1"}]})
    payment.update_data = AsyncMock()
    payment._update_related_records_after_payment = AsyncMock()
    payment._push_dashboard_refresh = AsyncMock()
    assert await payment.process_webhook("charge.failed", {"reference": "r1"}) is True
    payment._update_related_records_after_payment.assert_not_awaited()
    for call in payment.update_data.await_args_list:
        assert call.args[0] != "payments"


async def test_flag_payment_for_refund_sets_status_and_notifies_staff(mock_db):
    payment = Payment(mock_db)
    mock_db.commit = AsyncMock()
    mock_db.select = AsyncMock(return_value=[{"id": "admin1"}, {"id": "staff1"}])
    with patch("src.services.notification.NotificationService") as notif:
        notif.return_value.publish_user_notification = AsyncMock()
        await payment.flag_payment_for_refund("p1", reason="seat gone", context={"booking_id": "b1"})
    sql, params = mock_db.commit.await_args.args
    assert params[0] == "p1" and params[2] == "refund_pending"
    # Passed as a dict: the DB layer encodes jsonb params itself.
    assert params[1]["refund_required"] is True
    assert notif.return_value.publish_user_notification.await_count == 2


async def test_confirm_wallet_topup_locks_payment_row(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "status": "success", "amount": Decimal("5000"), "metadata": {"account_id": "a1"}, "reference": "r1"}],
        [],  # not yet credited
    ])
    payment.credit_wallet = AsyncMock(return_value={"balance": 5000.0, "transaction": {"id": "t1"}})
    payment._notify_wallet_deposit = AsyncMock()
    result = await payment.confirm_wallet_topup("p1")
    assert "FOR UPDATE" in mock_db.select.await_args_list[0].args[0]
    assert result["already_credited"] is False
    payment.credit_wallet.assert_awaited_once()


async def test_confirm_wallet_topup_unique_violation_is_already_credited(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "status": "completed", "amount": Decimal("5000"), "metadata": {"account_id": "a1"}}],
        [],
    ])

    class _UniqueViolation(Exception):
        sqlstate = "23505"

    payment.credit_wallet = AsyncMock(side_effect=_UniqueViolation("dup"))
    payment._notify_wallet_deposit = AsyncMock()
    result = await payment.confirm_wallet_topup("p1")
    assert result == {"already_credited": True}
    payment._notify_wallet_deposit.assert_not_awaited()


async def test_confirm_wallet_topup_already_credited(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "status": "completed", "amount": Decimal("5000"), "metadata": {"account_id": "a1"}}],
        [{"id": "t-existing"}],
    ])
    payment.credit_wallet = AsyncMock()
    assert await payment.confirm_wallet_topup("p1") == {"already_credited": True}
    payment.credit_wallet.assert_not_awaited()


async def test_pay_from_wallet_leaves_rollback_to_caller(mock_db):
    payment = Payment(mock_db)
    payment.debit_wallet = AsyncMock(return_value={"balance": 0, "transaction": {"id": "t1"}})
    payment.create_manual_payment = AsyncMock(side_effect=RuntimeError("boom"))
    payment.credit_wallet = AsyncMock()
    with pytest.raises(RuntimeError):
        await payment.pay_from_wallet("a1", 100, "pt", refund_on_failure=False)
    payment.credit_wallet.assert_not_awaited()


async def test_linked_manual_payment_rejects_non_pending_booking(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(return_value=[{"id": "b1", "booking_status": "cancelled", "account_id": "a1"}])
    payment.create_manual_payment = AsyncMock()
    with pytest.raises(HTTPException) as exc_info:
        await payment.create_linked_manual_payment("tee_time_booking", "b1")
    assert exc_info.value.status_code == 400
    assert "FOR UPDATE" in mock_db.select.await_args.args[0]
    payment.create_manual_payment.assert_not_awaited()


async def test_linked_manual_payment_never_overwrites_payment_id(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(return_value=[{"id": "b1", "booking_status": "pending", "payment_id": "p-existing"}])
    payment.create_manual_payment = AsyncMock()
    with pytest.raises(HTTPException) as exc_info:
        await payment.create_linked_manual_payment("tee_time_booking", "b1")
    assert exc_info.value.status_code == 409
    payment.create_manual_payment.assert_not_awaited()


async def test_list_payments_success_filter_covers_legacy_rows(mock_db):
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[[{"id": "p1", "status": "success"}], [{"total": 1}]])
    result = await payment.list_payments(status="completed")
    sql, params = mock_db.select.await_args_list[0].args
    assert "ANY(" in sql
    assert set(params[0]) >= {"completed", "success"}
    assert result["data"][0]["status"] == "completed"


async def test_list_payments_pending_tab_filters_rows_and_total(mock_db):
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[[], [{"total": 17}]])

    result = await payment.list_payments(status="pending_or_processing", page=2, page_size=15)

    (row_sql, row_params), (count_sql, count_params) = [
        call.args for call in mock_db.select.await_args_list
    ]
    assert "p.status = ANY($1::text[])" in row_sql
    assert "p.status = ANY($1::text[])" in count_sql
    assert row_params[0] == ["pending", "processing"]
    assert count_params == (row_params[0],)
    assert result["meta"]["total"] == 17


async def test_list_payments_search_is_server_side_and_escaped(mock_db):
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[[], [{"total": 0}]])
    await payment.list_payments(search=" 50%_off ")
    sql, params = mock_db.select.await_args_list[0].args
    assert "ILIKE $1" in sql and "a.email ILIKE $1" in sql
    assert params[0] == "%50\\%\\_off%"
    count_sql, count_params = mock_db.select.await_args_list[1].args
    assert "payment_types pt" in count_sql and count_params == (params[0],)


async def test_list_payments_filters_by_day_type_channel_and_amount(mock_db):
    from datetime import date as _date
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[[], [{"total": 0}]])
    await payment.list_payments(search="20,000", start=_date(2026, 10, 1), end=_date(2026, 10, 31),
                                type_code="tee_time", channel="wallet")
    sql, params = mock_db.select.await_args_list[0].args
    assert "AT TIME ZONE 'Africa/Lagos')::date >= $1" in sql and "<= $2" in sql
    assert "= $3" in sql and "LOWER(COALESCE(p.method, '')) = 'wallet'" in sql
    assert "p.amount = $5" in sql and params[:5] == (_date(2026, 10, 1), _date(2026, 10, 31), "tee_time", "%20,000%", Decimal("20000"))
    with pytest.raises(Exception, match="Unknown channel"):
        await payment.list_payments(channel="cheque")


async def test_payment_status_endpoint_rejects_other_golfer(mock_db):
    from src.modules.payment.router import get_payment_status
    mock_db.select = AsyncMock(return_value=[{"id": "p1", "metadata": {"account_id": "owner"}, "created_by": None}])
    with pytest.raises(HTTPException) as exc_info:
        await get_payment_status("p1", mock_db, {"sub": "intruder", "account_type": "golfer"})
    assert exc_info.value.status_code == 403


async def test_payment_status_endpoint_allows_owner(mock_db):
    from src.modules.payment.router import get_payment_status_by_reference
    mock_db.select = AsyncMock(return_value=[{"id": "p1", "metadata": '{"account_id": "owner"}', "created_by": None}])
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_payment.return_value.get_payment_status_by_reference = AsyncMock(return_value={"status": "success"})
        result = await get_payment_status_by_reference("r1", mock_db, {"sub": "owner", "account_type": "golfer"})
    assert result is not None


async def test_verify_endpoint_rejects_other_golfer(mock_db):
    from src.modules.payment.router import verify_payment
    mock_db.select = AsyncMock(return_value=[{"id": "p1", "metadata": {"account_id": "owner"}, "created_by": None}])
    with patch("src.modules.payment.router.Payment") as mock_payment:
        mock_payment.return_value._normalize_scanned_payment_reference = Mock(return_value="r1")
        mock_payment.return_value.verify_payment = AsyncMock()
        with pytest.raises(HTTPException) as exc_info:
            await verify_payment("r1", mock_db, mock_db, {"sub": "intruder", "account_type": "golfer"})
        mock_payment.return_value.verify_payment.assert_not_awaited()
    assert exc_info.value.status_code == 403


@pytest.mark.parametrize("call", ["accounts", "account", "summary", "allocations"])
async def test_payment_account_reads_are_staff_only(mock_db, mock_request, call):
    from src.modules.payment import router as r
    golfer = {"sub": "g1", "account_type": "golfer"}
    with pytest.raises(HTTPException) as exc_info:
        if call == "accounts":
            await r.get_payment_accounts(mock_request, None, mock_db, golfer)
        elif call == "account":
            await r.get_payment_account("acc", mock_db, golfer)
        elif call == "summary":
            await r.get_account_summary("acc", None, None, mock_db, golfer)
        else:
            await r.get_payment_allocations("p1", mock_db, golfer)
    assert exc_info.value.status_code == 403


# ---------------------------------------------------------------------------
# Wallet refunds (tee-time cancellation / closure / late payment) and
# admin-only per-golfer price overrides.
# ---------------------------------------------------------------------------

async def test_refund_payment_to_wallet_credits_and_marks_refunded(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "amount": Decimal("26000"), "status": "completed", "metadata": {}}],
        [],  # no wallet refund yet
    ])
    mock_db.commit = AsyncMock()
    payment.credit_wallet = AsyncMock(return_value={"balance": 26000.0, "transaction": {"id": "wt1"}})
    payment._push_dashboard_refresh = AsyncMock()

    result = await payment.refund_payment_to_wallet(
        "p1", "a1", reason="Cancelled by golfer", context={"booking_id": "b1"}, refunded_by="a1"
    )
    assert "FOR UPDATE" in mock_db.select.await_args_list[0].args[0]
    payment.credit_wallet.assert_awaited_once()
    args, kwargs = payment.credit_wallet.await_args
    assert args == ("a1", 26000.0)
    assert kwargs["payment_id"] == "p1" and kwargs["transaction_type"] == "refund"
    sql, params = mock_db.commit.await_args.args
    assert params[2] == "refunded"
    assert params[1]["refund_method"] == "wallet" and params[1]["booking_id"] == "b1"
    assert result["status"] == "refunded" and result["already_refunded"] is False


async def test_refund_payment_to_wallet_is_idempotent(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "amount": Decimal("26000"), "status": "completed", "metadata": {}}],  # status rewritten by a racing verify
        [{"id": "wt1", "amount": Decimal("26000"), "balance_after": Decimal("26000")}],
    ])
    mock_db.commit = AsyncMock()
    payment.credit_wallet = AsyncMock()
    result = await payment.refund_payment_to_wallet("p1", "a1", reason="x")
    payment.credit_wallet.assert_not_awaited()
    assert result["already_refunded"] is True
    assert mock_db.commit.await_args.args[1][2] == "refunded"  # status re-asserted


async def test_refund_payment_to_wallet_rejects_unsettled_and_partial(mock_db):
    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "amount": Decimal("100"), "status": "pending", "metadata": {}}], [],
    ])
    payment.credit_wallet = AsyncMock()
    with pytest.raises(HTTPException) as exc_info:
        await payment.refund_payment_to_wallet("p1", "a1")
    assert exc_info.value.status_code == 400
    payment.credit_wallet.assert_not_awaited()

    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "amount": Decimal("100"), "status": "refund_pending", "metadata": {}}], [],
    ])
    mock_db.commit = AsyncMock()
    payment.credit_wallet = AsyncMock(return_value={"balance": 40.0, "transaction": {"id": "wt"}})
    payment._push_dashboard_refresh = AsyncMock()
    result = await payment.refund_payment_to_wallet("p1", "a1", amount=40)
    assert result["status"] == "partially_refunded"


@pytest.mark.parametrize("handler,needs_body", [
    ("set_tee_time_override", True), ("delete_tee_time_override", False),
    ("set_green_fee_override", True), ("delete_green_fee_override", False),
])
async def test_price_overrides_are_admin_only(mock_db, mock_request, handler, needs_body):
    from src.modules.payment import router

    fn = getattr(router, handler)
    mock_request.json = AsyncMock(return_value={"amount": 500})
    with patch("src.modules.payment.router.settings_service") as mock_settings:
        mock_settings.set_payment_tee_time_override = AsyncMock()
        mock_settings.set_payment_green_fee_override = AsyncMock()
        staff = {"sub": "s1", "account_type": "staff"}
        args = ("acc-1", mock_request, mock_db, staff) if needs_body else ("acc-1", mock_db, staff)
        with pytest.raises(HTTPException) as exc_info:
            await fn(*args)
        assert exc_info.value.status_code == 403
        admin = {"sub": "ad1", "account_type": "admin"}
        args = ("acc-1", mock_request, mock_db, admin) if needs_body else ("acc-1", mock_db, admin)
        assert await fn(*args) is not None


async def test_manual_tournament_payment_uses_member_tier_fee(mock_db):
    payment = Payment(_tx(mock_db))
    tournament = {"id": "t1", "entry_fee": 5000, "entry_fee_member": 3000,
                  "entry_fee_non_member": 8000, "start_date": "2026-11-01"}
    payment._resolve_account_by_identifier = AsyncMock(return_value={"id": "a1"})
    payment.get_data = AsyncMock(return_value={"data": [tournament]})
    registration_service = Mock()
    registration_service._register_account_to_tournament = AsyncMock(return_value={"id": "r1"})
    for is_member, expected in ((True, 3000.0), (False, 8000.0)):
        with patch("src.modules.tournament.manager.TournamentManager") as mgr, patch(
            "src.modules.tournament.service.TournamentService.is_member_for_tournament",
            new=AsyncMock(return_value=is_member),
        ) as member_check:
            mgr.return_value.service = registration_service
            target = await payment._prepare_manual_tournament_target(
                account_id="a1", tybid=None, tournament_id="t1", created_by="s1",
            )
        assert target["amount"] == expected
        assert member_check.await_args.args == ("a1", tournament)


async def test_tournament_fee_helper_falls_back_to_flat_entry_fee(mock_db):
    payment = Payment(mock_db)
    with patch(
        "src.modules.tournament.service.TournamentService.is_member_for_tournament",
        new=AsyncMock(return_value=True),
    ):
        assert await payment._tournament_entry_fee_for_account("a1", {"entry_fee": 5000}) == 5000.0
        assert await payment._tournament_entry_fee_for_account(
            "a1", {"entry_fee": 5000, "entry_fee_member": 2500}
        ) == 2500.0


# --- duplicate membership payments & Apple calendar-year renewals -------------


async def test_duplicate_membership_payment_is_refunded_not_moved(mock_db):
    from src.modules.membership.period import MembershipYearAlreadyCovered

    payment = Payment(_tx(mock_db))
    mock_db.select = AsyncMock(side_effect=[
        [],  # bookings
        [{"id": "m2", "status": "pending", "account_id": "a1", "start_date": None,
          "end_date": None, "auto_renewal": False, "membership_plan_id": "pl", "payment_id": "p1"}],
        [],  # round participants
    ])
    payment.refund_duplicate_membership_payment = AsyncMock()
    with patch("src.modules.membership.period.activate_membership_row",
               new=AsyncMock(side_effect=MembershipYearAlreadyCovered(2026, ["m1"]))), patch(
        "src.services.notification.NotificationService"
    ) as notif:
        notif.return_value.publish_user_notification = AsyncMock()
        await payment._update_related_records_after_payment("p1", "completed", None, {})
    payment.refund_duplicate_membership_payment.assert_awaited_once()
    args = payment.refund_duplicate_membership_payment.await_args.args
    assert args[0]["id"] == "m2" and args[1:] == ("p1", 2026)
    # no "membership activated" message for the duplicate
    notif.return_value.publish_user_notification.assert_not_awaited()


async def test_refund_duplicate_membership_payment_wallet_and_notifications(mock_db):
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[
        [{"account_id": "a1"}],  # payer from payment metadata
        [{"id": "m2"}],          # cancel duplicate row
    ])
    payment.refund_payment_to_wallet = AsyncMock(return_value={
        "refund_amount": 50000.0, "status": "refunded", "wallet_balance": 50000.0,
    })
    payment._notify_staff = AsyncMock()
    with patch("src.services.notification.NotificationService") as notif:
        notif.return_value.publish_user_notification = AsyncMock()
        await payment.refund_duplicate_membership_payment(
            {"id": "m2", "account_id": "a1"}, "p1", 2026
        )
    cancel_sql = mock_db.select.await_args_list[1].args[0]
    assert "status = 'cancelled'" in cancel_sql and "<> 'active'" in cancel_sql
    refund = payment.refund_payment_to_wallet.await_args
    assert refund.args == ("p1", "a1")
    assert refund.kwargs["context"]["refund_trigger"] == "duplicate_membership_payment"
    msg = notif.return_value.publish_user_notification.await_args.kwargs
    assert msg["user_id"] == "a1" and "refunded to your wallet" in msg["message"]
    assert payment._notify_staff.await_args.kwargs["notification_type"] == (
        "membership_duplicate_payment_refunded"
    )


async def test_refund_duplicate_membership_failure_alerts_staff(mock_db):
    payment = Payment(mock_db)
    mock_db.select = AsyncMock(side_effect=[[{"account_id": None}], []])
    payment.refund_payment_to_wallet = AsyncMock(side_effect=RuntimeError("wallet down"))
    payment._notify_staff = AsyncMock()
    assert await payment.refund_duplicate_membership_payment(
        {"id": "m2", "account_id": "a1"}, "p1", 2026
    ) is None
    assert payment.refund_payment_to_wallet.await_args.args == ("p1", "a1")
    assert payment._notify_staff.await_args.kwargs["notification_type"] == (
        "membership_duplicate_refund_failed"
    )


def _apple_payment(mock_db, membership):
    payment = Payment(_tx(mock_db))
    payment.get_data = AsyncMock(return_value=membership)
    payment.update_data = AsyncMock()
    return payment


def _ms(dt):
    from datetime import datetime, timezone
    return int(datetime(*dt, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)


async def test_apple_renewal_never_overwrites_end_date_and_creates_new_year_row(mock_db):
    from datetime import date

    row = {"id": "m1", "account_id": "a1", "membership_plan_id": "pl", "status": "active",
           "start_date": date(2026, 3, 5), "end_date": date(2026, 12, 31), "auto_renewal": True}
    payment = _apple_payment(mock_db, row)
    mock_db.select = AsyncMock(side_effect=[
        [],                               # active rows ending 2027+
        [{"id": "m1"}],                   # unlink old row
        [{"membership_number": "R1"}],    # person's number
        [{"id": "m-2027"}],               # INSERT new row
    ])
    with patch("src.modules.membership.active.club_today", return_value=date(2027, 3, 5)), patch(
        "src.services.notification.NotificationService"
    ) as notif:
        notif.return_value.publish_user_notification = AsyncMock()
        await payment._apply_apple_subscription_event(
            "DID_RENEW", None,
            {"originalTransactionId": "otx", "purchaseDate": _ms((2027, 3, 5)),
             "expiresDate": _ms((2028, 3, 5)), "productId": "tyb.annual", "environment": "Production"},
            None,
        )
    insert_sql, params = mock_db.select.await_args_list[3].args
    assert insert_sql.strip().startswith("INSERT INTO account_memberships")
    assert params[3] == "active" and params[4:6] == (date(2027, 1, 1), date(2027, 12, 31))
    assert "otx" in params and "apple_expires_at" in insert_sql
    assert "apple_original_transaction_id = NULL" in mock_db.select.await_args_list[1].args[0]
    payment.update_data.assert_not_awaited()  # old row's end_date untouched


async def test_legacy_apple_renewal_mid_year_extends_to_next_uncovered_year(mock_db):
    # Legacy Apple subscriptions renew on Apple's anniversary (June here),
    # long before the 1 November window: the member has paid, so cover is
    # extended to the next calendar year that isn't covered (2027).
    from datetime import date

    row = {"id": "m1", "account_id": "a1", "membership_plan_id": "pl", "status": "active",
           "start_date": date(2026, 1, 1), "end_date": date(2026, 12, 31), "auto_renewal": True}
    payment = _apple_payment(mock_db, row)
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "m1", "status": "active", "start_date": date(2026, 1, 1),
          "end_date": date(2026, 12, 31)}],  # active rows (2026 covered)
        [{"id": "m1"}],                       # unlink old row
        [{"membership_number": "R1"}],        # person's number
        [{"id": "m-2027"}],                   # INSERT 2027 row
    ])
    with patch("src.modules.membership.active.club_today", return_value=date(2026, 6, 1)), patch(
        "src.services.notification.NotificationService"
    ) as notif:
        notif.return_value.publish_user_notification = AsyncMock()
        await payment._apply_apple_subscription_event(
            "DID_RENEW", None,
            {"originalTransactionId": "otx", "purchaseDate": _ms((2026, 6, 1)),
             "expiresDate": _ms((2027, 6, 1))},
            None,
        )
    insert_sql, params = mock_db.select.await_args_list[3].args
    assert insert_sql.strip().startswith("INSERT INTO account_memberships")
    assert params[4:6] == (date(2027, 1, 1), date(2027, 12, 31))
    payment.update_data.assert_not_awaited()  # old row untouched


async def test_new_apple_purchase_is_not_activated_and_staff_are_told(mock_db):
    payment = _apple_payment(mock_db, None)
    payment._notify_staff = AsyncMock()
    await payment._apply_apple_subscription_event(
        "SUBSCRIBED", "INITIAL_BUY",
        {"originalTransactionId": "otx-new", "productId": "tyb.annual"}, None,
    )
    payment.update_data.assert_not_awaited()
    kwargs = payment._notify_staff.await_args.kwargs
    assert kwargs["notification_type"] == "apple_membership_purchase_rejected"
    assert kwargs["data"]["original_transaction_id"] == "otx-new"


async def test_apple_expired_does_not_end_a_running_calendar_year(mock_db):
    from datetime import date

    row = {"id": "m1", "account_id": "a1", "status": "active",
           "start_date": date(2027, 1, 1), "end_date": date(2027, 12, 31)}
    payment = _apple_payment(mock_db, row)
    with patch("src.modules.membership.active.club_today", return_value=date(2027, 11, 5)):
        await payment._apply_apple_subscription_event(
            "EXPIRED", "VOLUNTARY",
            {"originalTransactionId": "otx", "expiresDate": _ms((2027, 11, 5))}, None,
        )
    update = payment.update_data.await_args.args[2]
    assert "status" not in update and "end_date" not in update


async def test_apple_refund_still_ends_membership(mock_db):
    from datetime import date

    row = {"id": "m1", "account_id": "a1", "status": "active",
           "start_date": date(2027, 1, 1), "end_date": date(2027, 12, 31)}
    payment = _apple_payment(mock_db, row)
    await payment._apply_apple_subscription_event(
        "REFUND", None, {"originalTransactionId": "otx"}, None,
    )
    assert payment.update_data.await_args.args[2]["status"] == "expired"


# --- verify/webhook locking, savepoints, post-commit side effects -------------


class _FakeSavepointConn:
    """Stands in for the shared transaction connection: records each
    SAVEPOINT block's outcome (None = released, else the exception type that
    rolled it back)."""

    def __init__(self):
        self.savepoints = []

    def transaction(self):
        conn = self

        class _Savepoint:
            async def __aenter__(self_inner):
                return None

            async def __aexit__(self_inner, exc_type, exc, tb):
                conn.savepoints.append(exc_type)
                return False

        return _Savepoint()


def _in_transaction(conn):
    from src.core.database import current_connection

    return current_connection.set(conn)


async def test_verify_payment_already_completed_does_not_rerun_pipeline(mock_db):
    payment = Payment(_tx(mock_db))
    row = {"id": "p1", "reference": "r1", "status": "completed"}
    payment.get_data = AsyncMock(return_value={"data": [row]})
    payment.enrich_references = AsyncMock(side_effect=lambda x: x)
    payment.paystack.verify_transaction = AsyncMock()
    payment.update_data = AsyncMock()
    payment._update_related_records_after_payment = AsyncMock()
    result = await payment.verify_payment("r1")
    assert result["status"] == "success"
    payment.paystack.verify_transaction.assert_not_awaited()
    payment.update_data.assert_not_awaited()
    payment._update_related_records_after_payment.assert_not_awaited()


@pytest.mark.parametrize("locked_status", ["refunded", "refund_pending", "reversed", "completed"])
async def test_verify_payment_never_overwrites_status_settled_under_lock(mock_db, locked_status):
    """Read as pending, but by the time the row lock is held a webhook/refund
    has moved it on: verify must not write 'completed' over it or re-run the
    pipeline."""
    payment = Payment(_tx(mock_db))
    row = {"id": "p1", "reference": "r1", "status": "pending", "metadata": {}}
    payment.get_data = AsyncMock(return_value={"data": [row]})
    mock_db.select = AsyncMock(return_value=[{**row, "status": locked_status}])
    payment.enrich_references = AsyncMock(side_effect=lambda x: x)
    payment.paystack.verify_transaction = AsyncMock(
        return_value={"status": "success", "gateway_response": {}, "paid_at": None}
    )
    payment._generate_qr_code_for_payment = AsyncMock(return_value=None)
    payment.update_data = AsyncMock()
    payment._update_related_records_after_payment = AsyncMock()
    result = await payment.verify_payment("r1")
    lock_sql = mock_db.select.await_args.args[0]
    assert "FOR UPDATE" in lock_sql
    payment.update_data.assert_not_awaited()
    payment._update_related_records_after_payment.assert_not_awaited()
    expected = "success" if locked_status == "completed" else locked_status
    assert result["status"] == expected


async def test_verify_payment_runs_pipeline_inside_transaction_with_post_commit_notifications(mock_db):
    from src.services import payment as payment_module

    payment = Payment(_tx(mock_db))
    row = {"id": "p1", "reference": "r1", "status": "pending", "metadata": {}}
    stored = {**row, "status": "completed"}
    payment.get_data = AsyncMock(side_effect=[{"data": [row]}, {"data": [stored]}, {"data": [stored]}])
    mock_db.select = AsyncMock(return_value=[row])
    payment.update_data = AsyncMock()
    payment._sync_payment_allocations_from_paystack = AsyncMock()
    payment._generate_qr_code_for_payment = AsyncMock(return_value=None)
    payment.enrich_references = AsyncMock(side_effect=lambda x: x)
    payment.paystack.verify_transaction = AsyncMock(
        return_value={"status": "success", "gateway_response": {}, "paid_at": None}
    )
    sent = []

    async def _send(**kwargs):
        sent.append(kwargs)

    async def _pipeline(*args, **kwargs):
        # A notification raised mid-transaction is only queued.
        await payment_module.run_after_commit(_send, title="Confirmed")
        assert sent == []

    payment._update_related_records_after_payment = AsyncMock(side_effect=_pipeline)
    payment.dashboard_realtime.publish_update = AsyncMock()
    await payment.verify_payment("r1")
    mock_db.transaction.assert_called()
    assert sent == [{"title": "Confirmed"}]


async def test_webhook_side_effects_dropped_when_transaction_rolls_back(mock_db):
    from src.services import payment as payment_module

    payment = Payment(_tx(mock_db))
    row = {"id": "p1", "reference": "r1", "status": "pending", "gateway_id": "g1", "metadata": {}}
    mock_db.select = AsyncMock(side_effect=[
        [],        # advisory lock
        [row],     # payment row lock
        [],        # no previous webhook event
        [{"id": "w1"}],  # webhook insert
    ])
    payment.get_data = AsyncMock(return_value={"data": [{"id": "g1"}]})
    payment.update_data = AsyncMock()
    payment._generate_qr_code_for_payment = AsyncMock(return_value=None)
    sent = []

    async def _send(**kwargs):
        sent.append(kwargs)

    async def _pipeline(*args, **kwargs):
        await payment_module.run_after_commit(_send, title="Payment refunded to your wallet")
        raise RuntimeError("db error -> transaction rolls back")

    payment._update_related_records_after_payment = AsyncMock(side_effect=_pipeline)
    with pytest.raises(RuntimeError):
        await payment.process_webhook("charge.success", {"reference": "r1"})
    assert sent == []  # no "refunded" message for a rolled-back transaction


async def test_webhook_side_effects_sent_after_commit(mock_db):
    from src.services import payment as payment_module

    payment = Payment(_tx(mock_db))
    row = {"id": "p1", "reference": "r1", "status": "pending", "gateway_id": "g1", "metadata": {}}
    mock_db.select = AsyncMock(side_effect=[[], [row], [], [{"id": "w1"}]])
    payment.get_data = AsyncMock(return_value={"data": [{"id": "g1"}]})
    payment.update_data = AsyncMock()
    payment._generate_qr_code_for_payment = AsyncMock(return_value=None)
    payment._sync_payment_allocations_from_paystack = AsyncMock()
    payment.dashboard_realtime.publish_update = AsyncMock()
    order = []
    tx = mock_db.transaction.return_value

    async def _exit(*args):
        order.append("commit")
        return None

    tx.__aexit__ = AsyncMock(side_effect=_exit)

    async def _send(**kwargs):
        order.append("notify")

    async def _pipeline(*args, **kwargs):
        await payment_module.run_after_commit(_send, title="Confirmed")

    payment._update_related_records_after_payment = AsyncMock(side_effect=_pipeline)
    assert await payment.process_webhook("charge.success", {"reference": "r1"}) is True
    assert order == ["commit", "notify"]
    payment.dashboard_realtime.publish_update.assert_awaited()  # also post-commit


async def test_refund_to_wallet_unique_violation_rolls_back_savepoint_only(mock_db):
    """A racing refund trips the one-refund-per-payment unique index: only
    the savepoint rolls back and the existing refund is reported."""
    from src.core.database import current_connection

    class _UniqueViolation(Exception):
        sqlstate = "23505"

    payment = Payment(mock_db)
    conn = _FakeSavepointConn()
    existing_tx = {"id": "wt1", "amount": Decimal("20000"), "balance_after": Decimal("20000")}
    mock_db.select = AsyncMock(side_effect=[
        [{"id": "p1", "amount": Decimal("20000"), "status": "completed", "metadata": {}}],  # lock
        [],             # no refund yet (racer not visible)
        [existing_tx],  # after the violation: the racer's refund
    ])
    payment.credit_wallet = AsyncMock(side_effect=_UniqueViolation("dup refund"))
    token = _in_transaction(conn)
    try:
        result = await payment.refund_payment_to_wallet("p1", "a1", reason="late")
    finally:
        current_connection.reset(token)
    assert result["already_refunded"] is True and result["refund_amount"] == 20000.0
    assert conn.savepoints == [_UniqueViolation]  # rolled back to the savepoint


async def test_apple_renewal_duplicate_insert_rolls_back_savepoint(mock_db):
    from datetime import date
    from src.core.database import current_connection

    row = {"id": "m1", "account_id": "a1", "membership_plan_id": "pl", "status": "active",
           "start_date": date(2026, 3, 5), "end_date": date(2026, 12, 31), "auto_renewal": True}
    payment = _apple_payment(mock_db, row)
    mock_db.select = AsyncMock(return_value=[{"id": "m1"}])
    conn = _FakeSavepointConn()
    with patch("src.modules.membership.period.get_active_rows", new=AsyncMock(return_value=[])), patch(
        "src.modules.membership.period.apple_renewal_period",
        return_value=(date(2027, 1, 1), date(2027, 12, 31)),
    ), patch(
        "src.modules.membership.period.insert_active_membership_row",
        new=AsyncMock(return_value=None),  # unique index rejected it (error swallowed)
    ):
        token = _in_transaction(conn)
        try:
            new_id = await payment._create_apple_renewal_row(row, "otx", date(2027, 3, 5), {})
        finally:
            current_connection.reset(token)
    assert new_id is None
    assert len(conn.savepoints) == 1 and conn.savepoints[0] is not None  # rolled back
    relink_sql, params = mock_db.select.await_args.args
    assert "apple_original_transaction_id = $2" in relink_sql and params == ("m1", "otx")


async def test_apple_refund_also_expires_bonus_year_rows_sharing_payment(mock_db):
    from datetime import date

    row = {"id": "m1", "account_id": "a1", "status": "active", "payment_id": "pay-1",
           "start_date": date(2026, 11, 5), "end_date": date(2026, 12, 31)}
    payment = _apple_payment(mock_db, row)
    mock_db.select = AsyncMock(return_value=[{"id": "m-2027"}])
    await payment._apply_apple_subscription_event(
        "REFUND", None, {"originalTransactionId": "otx"}, None,
    )
    assert payment.update_data.await_args.args[2]["status"] == "expired"
    sql, params = mock_db.select.await_args.args
    assert "SET status = 'expired'" in sql and "payment_id = $1 AND id <> $2" in sql
    assert params == ("pay-1", "m1")


async def test_apple_revoke_without_payment_link_touches_no_other_rows(mock_db):
    from datetime import date

    row = {"id": "m1", "account_id": "a1", "status": "active", "payment_id": None,
           "start_date": date(2027, 1, 1), "end_date": date(2027, 12, 31)}
    payment = _apple_payment(mock_db, row)
    mock_db.select = AsyncMock()
    await payment._apply_apple_subscription_event("REVOKE", None, {"originalTransactionId": "otx"}, None)
    mock_db.select.assert_not_awaited()
    assert payment.update_data.await_args.args[2]["status"] == "expired"


def _apple_iap_payment(mock_db, row):
    payment = Payment(_tx(mock_db))
    payment.get_data = AsyncMock(return_value={"data": [row]})
    payment.update_data = AsyncMock()
    payment.enrich_references = AsyncMock(side_effect=lambda r: dict(r))
    payment._update_related_records_after_payment = AsyncMock()
    payment._push_dashboard_refresh = AsyncMock()
    payment.apple_iap.verify_receipt = AsyncMock(
        return_value={"environment": "Production", "product_id": "p", "transaction_id": "T1", "raw_response": {}}
    )
    return payment


async def test_apple_receipt_cannot_pay_a_non_apple_payment(mock_db):
    payment = _apple_iap_payment(mock_db, {"id": "p1", "method": "paystack", "status": "pending"})
    with pytest.raises(HTTPException):
        await payment.verify_apple_iap_payment("p1", "receipt")
    payment.apple_iap.verify_receipt.assert_not_awaited()


async def test_apple_receipt_on_settled_or_held_payment_changes_nothing(mock_db):
    for status in ("completed", "refunded"):
        payment = _apple_iap_payment(mock_db, {"id": "p1", "method": "apple_iap", "status": status})
        result = await payment.verify_apple_iap_payment("p1", "receipt")
        assert result["status"] in ("completed", "success", "refunded")
        payment.apple_iap.verify_receipt.assert_not_awaited()
        payment.update_data.assert_not_awaited()


async def test_apple_transaction_settles_only_one_payment(mock_db):
    payment = _apple_iap_payment(mock_db, {"id": "p1", "method": "apple_iap", "status": "pending"})
    mock_db.select = AsyncMock(side_effect=[[], [{"id": "p1", "status": "pending"}], [{"id": "p0"}]])
    with pytest.raises(HTTPException) as exc_info:
        await payment.verify_apple_iap_payment("p1", "receipt")
    assert exc_info.value.status_code == 409
    payment.update_data.assert_not_awaited()


async def test_apple_receipt_settles_a_pending_apple_payment(mock_db):
    payment = _apple_iap_payment(mock_db, {"id": "p1", "method": "apple_iap", "status": "pending"})
    mock_db.select = AsyncMock(side_effect=[[], [{"id": "p1", "status": "pending"}], []])
    result = await payment.verify_apple_iap_payment("p1", "receipt", expected_bundle_id="evil", expected_product_id="free")
    assert result["status"] == "completed" or result["status"] == "success"
    assert payment.update_data.await_args.args[2]["gateway_transaction_id"] == "T1"
    assert "pg_advisory_xact_lock" in mock_db.select.await_args_list[0].args[0]
    payment.apple_iap.verify_receipt.assert_awaited_once_with(receipt_data="receipt")


async def test_apple_receipt_checks_bundle_product_and_sandbox():
    from src.services.apple_iap import AppleIAPService

    def response(env="Production", bundle="com.tybigcc.aiq", product="tyb.fee"):
        return {
            "status": 0,
            "environment": env,
            "receipt": {"bundle_id": bundle, "in_app": [{"product_id": product, "transaction_id": "T1", "purchase_date_ms": "1"}]},
        }

    service = AppleIAPService()
    service.bundle_id, service.product_ids, service.allow_sandbox = "com.tybigcc.aiq", {"tyb.fee"}, False
    for bad in (response(env="Sandbox"), response(bundle="com.other.app"), response(product="tyb.free")):
        service._verify_with_url = AsyncMock(return_value=bad)
        with pytest.raises(HTTPException):
            await service.verify_receipt("receipt")
    service._verify_with_url = AsyncMock(return_value=response())
    assert (await service.verify_receipt("receipt"))["transaction_id"] == "T1"
    service.product_ids = set()
    with pytest.raises(HTTPException):
        await service.verify_receipt("receipt")


@pytest.mark.asyncio
@pytest.mark.parametrize("gateway_name, allocated", [("wallet", False), ("manual", True)])
async def test_wallet_payments_are_not_split_again(mock_db, gateway_name, allocated):
    # Wallet money was split on Paystack at top-up; spending it must not allocate again.
    payment = Payment(mock_db)
    payment.get_data = AsyncMock(return_value={"data": [{"id": "gw-1"}]})
    payment.create_data = AsyncMock(return_value={"id": "pay-1"})
    payment.enrich_references = AsyncMock(side_effect=lambda r: r)
    payment._push_dashboard_refresh = AsyncMock()
    with patch("src.modules.payment.manager.PaymentAccountManager") as mgr_cls:
        mgr = mgr_cls.return_value
        mgr.get_default_allocations_for_payment_type = AsyncMock(
            return_value=[{"payment_account_id": "acc", "allocation_percentage": 100}]
        )
        mgr.allocate_payment_to_accounts = AsyncMock()
        await payment.create_manual_payment(
            amount=1000, payment_type_id="pt-tee", method=gateway_name, gateway_name=gateway_name
        )
    assert mgr.allocate_payment_to_accounts.await_count == (1 if allocated else 0)


async def test_get_account_summary_aggregates_allocations(mock_db):
    from decimal import Decimal
    from src.modules.payment.manager import PaymentAccountManager
    mgr = PaymentAccountManager(mock_db)
    mgr.service.repository.get_payment_account = AsyncMock(return_value={"id": "acc1"})
    mock_db.select = AsyncMock(return_value=[{"total_credits": Decimal("150000.00"), "transaction_count": 3}])
    result = await mgr.service.get_account_summary("acc1", {})
    assert result["total_credits"] == 150000.0
    assert result["transaction_count"] == 3
    assert result["balance"] == 150000.0
    assert result["total_debits"] == 0.0


async def test_get_account_statements_filters_and_formats(mock_db):
    from decimal import Decimal
    from datetime import datetime
    from src.modules.payment.manager import PaymentAccountManager
    mgr = PaymentAccountManager(mock_db)
    mock_db.select = AsyncMock(return_value=[{
        "id": "al1", "created_at": datetime(2026, 11, 1), "allocation_amount": Decimal("1000.00"),
        "allocation_percentage": Decimal("50.0"), "notes": None, "payment_account_id": "acc1",
        "payment_id": "p1", "payment_reference": "REF1", "method": "wallet", "status": "completed",
    }])
    result = await mgr.service.get_account_statements(
        {"account_id": "acc1", "start_date": datetime(2026, 11, 1), "end_date": datetime(2026, 11, 30)}
    )
    assert isinstance(result, list) and len(result) == 1
    assert result[0]["type"] == "credit"
    assert result[0]["payment_reference"] == "REF1"
    called_sql = mock_db.select.await_args.args[0]
    assert "payment_account_id" in called_sql and "created_at" in called_sql
    assert "acc1" in mock_db.select.await_args.args[1]
