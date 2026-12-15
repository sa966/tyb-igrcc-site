"""
Unit tests for admin payment notification emails.
Tests that admin notifications are sent correctly for each payment type.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.notification import NotificationService


@pytest.fixture
def notification_service():
    """Create a NotificationService instance with mocked dependencies."""
    service = NotificationService()
    service.db = AsyncMock()
    return service


@pytest.fixture
def sample_template_variables():
    """Sample template variables for payment notifications."""
    return {
        "subject": "Payment Confirmed",
        "message": "Your payment has been confirmed",
        "payment_amount": "5000",
        "payment_reference": "PAY-12345",
        "payment_status": "confirmed",
        "payment_date": "2026-07-28",
    }


class TestSendSingleAdminPaymentEmail:
    """Tests for _send_single_admin_payment_email method."""

    @pytest.mark.asyncio
    async def test_send_single_admin_email_success(self, notification_service):
        """Test successful admin email send."""
        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_admin_payment_notification_email = AsyncMock(
                return_value=True
            )

            result = await notification_service._send_single_admin_payment_email(
                admin_email="admin@example.com",
                user_email="user@example.com",
                user_name="John Doe",
                notification_type="payment_confirmed",
                template_variables={"payment_amount": "5000"},
            )

            assert result is True
            mock_email.send_admin_payment_notification_email.assert_called_once()
            call_kwargs = mock_email.send_admin_payment_notification_email.call_args
            assert call_kwargs[1]["recipient_email"] == "admin@example.com"
            assert call_kwargs[1]["recipient_name"] == "Admin"
            assert call_kwargs[1]["use_template_file"] is True
            # Check admin-specific variables
            variables = call_kwargs[1]["template_variables"]
            assert variables["admin_notification"] is True
            assert variables["user_email"] == "user@example.com"
            assert variables["user_name"] == "John Doe"
            assert variables["notification_type_label"] == "Payment Confirmed"

    @pytest.mark.asyncio
    async def test_send_single_admin_email_returns_false_on_failure(
        self, notification_service
    ):
        """Test admin email returns False when send fails."""
        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_admin_payment_notification_email = AsyncMock(
                return_value=False
            )

            result = await notification_service._send_single_admin_payment_email(
                admin_email="admin@example.com",
                user_email="user@example.com",
                user_name="John Doe",
                notification_type="payment_confirmed",
                template_variables={},
            )

            assert result is False

    @pytest.mark.asyncio
    async def test_send_single_admin_email_skips_empty_email(
        self, notification_service
    ):
        """Test that empty admin email is skipped."""
        result = await notification_service._send_single_admin_payment_email(
            admin_email="",
            user_email="user@example.com",
            user_name="John Doe",
            notification_type="payment_confirmed",
            template_variables={},
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_send_single_admin_email_skips_same_email(
        self, notification_service
    ):
        """Test that admin email is skipped when it matches user email."""
        result = await notification_service._send_single_admin_payment_email(
            admin_email="user@example.com",
            user_email="user@example.com",
            user_name="John Doe",
            notification_type="payment_confirmed",
            template_variables={},
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_send_single_admin_email_handles_exception(
        self, notification_service
    ):
        """Test that exceptions during send are caught and return False."""
        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_admin_payment_notification_email = AsyncMock(
                side_effect=Exception("SMTP error")
            )

            result = await notification_service._send_single_admin_payment_email(
                admin_email="admin@example.com",
                user_email="user@example.com",
                user_name="John Doe",
                notification_type="payment_confirmed",
                template_variables={},
            )

            assert result is False

    @pytest.mark.asyncio
    async def test_notification_type_label_formatting(self, notification_service):
        """Test that notification type is properly formatted as a label."""
        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_admin_payment_notification_email = AsyncMock(
                return_value=True
            )

            await notification_service._send_single_admin_payment_email(
                admin_email="admin@example.com",
                user_email="user@example.com",
                user_name="John Doe",
                notification_type="tee_time_payment_failed",
                template_variables={},
            )

            call_kwargs = mock_email.send_admin_payment_notification_email.call_args
            variables = call_kwargs[1]["template_variables"]
            assert variables["notification_type_label"] == "Tee Time Payment Failed"


class TestSendAdminPaymentNotification:
    """Tests for _send_admin_payment_notification method."""

    @pytest.mark.asyncio
    async def test_sends_to_multiple_admins_in_parallel(
        self, notification_service, sample_template_variables
    ):
        """Test that emails are sent to multiple admins using asyncio.gather."""
        admin_emails = ["admin1@example.com", "admin2@example.com", "admin3@example.com"]

        with patch(
            "src.services.notification.settings_service"
        ) as mock_settings, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_settings.get_payment_notification_emails = AsyncMock(
                return_value=admin_emails
            )
            mock_email.send_admin_payment_notification_email = AsyncMock(
                return_value=True
            )

            await notification_service._send_admin_payment_notification(
                notification_type="payment_confirmed",
                template_variables=sample_template_variables,
                user_email="user@example.com",
                user_name="John Doe",
            )

            # Should be called once for each admin email
            assert mock_email.send_admin_payment_notification_email.call_count == 3

    @pytest.mark.asyncio
    async def test_skips_when_no_admin_emails_configured(
        self, notification_service, sample_template_variables
    ):
        """Test that no emails are sent when admin list is empty."""
        with patch(
            "src.services.notification.settings_service"
        ) as mock_settings, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_settings.get_payment_notification_emails = AsyncMock(return_value=[])
            mock_email.send_admin_payment_notification_email = AsyncMock()

            await notification_service._send_admin_payment_notification(
                notification_type="payment_confirmed",
                template_variables=sample_template_variables,
                user_email="user@example.com",
                user_name="John Doe",
            )

            mock_email.send_admin_payment_notification_email.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_settings_service_error(
        self, notification_service, sample_template_variables
    ):
        """Test graceful handling when settings service fails."""
        with patch(
            "src.services.notification.settings_service"
        ) as mock_settings, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_settings.get_payment_notification_emails = AsyncMock(
                side_effect=Exception("DB connection error")
            )
            mock_email.send_admin_payment_notification_email = AsyncMock()

            # Should not raise
            await notification_service._send_admin_payment_notification(
                notification_type="payment_confirmed",
                template_variables=sample_template_variables,
                user_email="user@example.com",
                user_name="John Doe",
            )

            mock_email.send_admin_payment_notification_email.assert_not_called()

    @pytest.mark.asyncio
    async def test_one_failed_email_does_not_block_others(
        self, notification_service, sample_template_variables
    ):
        """Test that one failed email doesn't prevent others from being sent."""
        admin_emails = ["admin1@example.com", "admin2@example.com"]

        with patch(
            "src.services.notification.settings_service"
        ) as mock_settings, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_settings.get_payment_notification_emails = AsyncMock(
                return_value=admin_emails
            )
            # First email succeeds, second fails
            mock_email.send_admin_payment_notification_email = AsyncMock(
                side_effect=[True, False]
            )

            # Should not raise
            await notification_service._send_admin_payment_notification(
                notification_type="payment_confirmed",
                template_variables=sample_template_variables,
                user_email="user@example.com",
                user_name="John Doe",
            )

            assert mock_email.send_admin_payment_notification_email.call_count == 2

    @pytest.mark.asyncio
    async def test_exception_in_one_email_does_not_block_others(
        self, notification_service, sample_template_variables
    ):
        """Test that exception in one email doesn't prevent others."""
        admin_emails = ["admin1@example.com", "admin2@example.com"]

        with patch(
            "src.services.notification.settings_service"
        ) as mock_settings, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_settings.get_payment_notification_emails = AsyncMock(
                return_value=admin_emails
            )
            # First email raises exception, second succeeds
            mock_email.send_admin_payment_notification_email = AsyncMock(
                side_effect=[Exception("SMTP error"), True]
            )

            # Should not raise due to return_exceptions=True
            await notification_service._send_admin_payment_notification(
                notification_type="payment_confirmed",
                template_variables=sample_template_variables,
                user_email="user@example.com",
                user_name="John Doe",
            )

            assert mock_email.send_admin_payment_notification_email.call_count == 2


class TestPaymentTypeAdminNotifications:
    """Tests that admin notifications are triggered for each payment type."""

    @pytest.mark.asyncio
    async def test_payment_confirmed_triggers_admin_notification(
        self, notification_service
    ):
        """Test that payment_confirmed triggers admin notification."""
        with patch.object(
            notification_service, "_send_admin_payment_notification", new_callable=AsyncMock
        ) as mock_admin, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_email.send_payment_confirmation_email = AsyncMock(return_value=True)
            notification_service.db.select = AsyncMock(
                return_value=[{"email": "user@example.com", "first_name": "John", "last_name": "Doe"}]
            )

            await notification_service._send_email_notification(
                user_id="user-123",
                notification_type="payment_confirmed",
                title="Payment Confirmed",
                message="Your payment was confirmed",
                data={"payment_amount": "5000"},
                action_url=None,
                notification_id="notif-123",
            )

            mock_admin.assert_called_once()

    @pytest.mark.asyncio
    async def test_tee_time_payment_success_triggers_admin_notification(
        self, notification_service
    ):
        """Test that tee_time_payment_success triggers admin notification."""
        with patch.object(
            notification_service, "_send_admin_payment_notification", new_callable=AsyncMock
        ) as mock_admin, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_email.send_tee_time_payment_success_email = AsyncMock(return_value=True)
            notification_service.db.select = AsyncMock(
                return_value=[{"email": "user@example.com", "first_name": "John", "last_name": "Doe"}]
            )

            await notification_service._send_email_notification(
                user_id="user-123",
                notification_type="tee_time_payment_success",
                title="Tee Time Payment Success",
                message="Your tee time payment was successful",
                data={"payment_amount": "10000"},
                action_url=None,
                notification_id="notif-123",
            )

            mock_admin.assert_called_once()

    @pytest.mark.asyncio
    async def test_tee_time_payment_failed_triggers_admin_notification(
        self, notification_service
    ):
        """Test that tee_time_payment_failed triggers admin notification."""
        with patch.object(
            notification_service, "_send_admin_payment_notification", new_callable=AsyncMock
        ) as mock_admin, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_email.send_tee_time_payment_failed_email = AsyncMock(return_value=True)
            notification_service.db.select = AsyncMock(
                return_value=[{"email": "user@example.com", "first_name": "John", "last_name": "Doe"}]
            )

            await notification_service._send_email_notification(
                user_id="user-123",
                notification_type="tee_time_payment_failed",
                title="Tee Time Payment Failed",
                message="Your tee time payment failed",
                data={"payment_amount": "10000"},
                action_url=None,
                notification_id="notif-123",
            )

            mock_admin.assert_called_once()

    @pytest.mark.asyncio
    async def test_membership_activated_triggers_admin_notification(
        self, notification_service
    ):
        """Test that membership_activated triggers admin notification."""
        with patch.object(
            notification_service, "_send_admin_payment_notification", new_callable=AsyncMock
        ) as mock_admin, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_email.send_membership_activated_email = AsyncMock(return_value=True)
            notification_service.db.select = AsyncMock(
                return_value=[{"email": "user@example.com", "first_name": "John", "last_name": "Doe"}]
            )

            await notification_service._send_email_notification(
                user_id="user-123",
                notification_type="membership_activated",
                title="Membership Activated",
                message="Your membership is now active",
                data={"plan_name": "Premium"},
                action_url=None,
                notification_id="notif-123",
            )

            mock_admin.assert_called_once()

    @pytest.mark.asyncio
    async def test_membership_payment_pending_triggers_admin_notification(
        self, notification_service
    ):
        """Test that membership_payment_pending triggers admin notification."""
        with patch.object(
            notification_service, "_send_admin_payment_notification", new_callable=AsyncMock
        ) as mock_admin, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_email.send_notification_email = AsyncMock(return_value=True)
            notification_service.db.select = AsyncMock(
                return_value=[{"email": "user@example.com", "first_name": "John", "last_name": "Doe"}]
            )

            await notification_service._send_email_notification(
                user_id="user-123",
                notification_type="membership_payment_pending",
                title="Membership Payment Pending",
                message="Your membership payment is being processed",
                data={"payment_amount": "25000"},
                action_url=None,
                notification_id="notif-123",
            )

            mock_admin.assert_called_once()

    @pytest.mark.asyncio
    async def test_non_payment_type_does_not_trigger_admin_notification(
        self, notification_service
    ):
        """Test that non-payment notification types don't trigger admin notification."""
        with patch.object(
            notification_service, "_send_admin_payment_notification", new_callable=AsyncMock
        ) as mock_admin, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            mock_email.send_round_invitation_email = AsyncMock(return_value=True)
            notification_service.db.select = AsyncMock(
                return_value=[{"email": "user@example.com", "first_name": "John", "last_name": "Doe"}]
            )

            await notification_service._send_email_notification(
                user_id="user-123",
                notification_type="round_invitation",
                title="Round Invitation",
                message="You've been invited to a round",
                data={"round_name": "Sunday Golf"},
                action_url="/rounds/123",
                notification_id="notif-123",
            )

            mock_admin.assert_not_called()

    @pytest.mark.asyncio
    async def test_admin_notification_only_sent_on_successful_user_email(
        self, notification_service
    ):
        """Test that admin notification is only sent when user email succeeds."""
        with patch.object(
            notification_service, "_send_admin_payment_notification", new_callable=AsyncMock
        ) as mock_admin, patch(
            "src.services.notification.email_sender"
        ) as mock_email:
            # User email fails
            mock_email.send_payment_confirmation_email = AsyncMock(return_value=False)
            notification_service.db.select = AsyncMock(
                return_value=[{"email": "user@example.com", "first_name": "John", "last_name": "Doe"}]
            )

            await notification_service._send_email_notification(
                user_id="user-123",
                notification_type="payment_confirmed",
                title="Payment Confirmed",
                message="Your payment was confirmed",
                data={"payment_amount": "5000"},
                action_url=None,
                notification_id="notif-123",
            )

            # Admin notification should NOT be sent when user email fails
            mock_admin.assert_not_called()


class TestAdminNotificationTemplateVariables:
    """Tests for admin notification template variable preparation."""

    @pytest.mark.asyncio
    async def test_admin_variables_include_user_info(self, notification_service):
        """Test that admin template variables include user information."""
        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_admin_payment_notification_email = AsyncMock(
                return_value=True
            )

            await notification_service._send_single_admin_payment_email(
                admin_email="admin@example.com",
                user_email="user@example.com",
                user_name="John Doe",
                notification_type="payment_confirmed",
                template_variables={"payment_amount": "5000"},
            )

            call_kwargs = mock_email.send_admin_payment_notification_email.call_args
            variables = call_kwargs[1]["template_variables"]

            assert variables["admin_notification"] is True
            assert variables["user_email"] == "user@example.com"
            assert variables["user_name"] == "John Doe"
            assert variables["notification_type_label"] == "Payment Confirmed"
            # Original variables should be preserved
            assert variables["payment_amount"] == "5000"

    @pytest.mark.asyncio
    async def test_admin_variables_preserve_original_data(self, notification_service):
        """Test that original template variables are preserved in admin email."""
        original_vars = {
            "payment_amount": "10000",
            "payment_reference": "PAY-ABC",
            "tee_date": "2026-08-01",
            "tee_time": "09:00",
        }

        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_admin_payment_notification_email = AsyncMock(
                return_value=True
            )

            await notification_service._send_single_admin_payment_email(
                admin_email="admin@example.com",
                user_email="user@example.com",
                user_name="John Doe",
                notification_type="tee_time_payment_success",
                template_variables=original_vars,
            )

            call_kwargs = mock_email.send_admin_payment_notification_email.call_args
            variables = call_kwargs[1]["template_variables"]

            # All original variables should be present
            assert variables["payment_amount"] == "10000"
            assert variables["payment_reference"] == "PAY-ABC"
            assert variables["tee_date"] == "2026-08-01"
            assert variables["tee_time"] == "09:00"


class TestGetPaymentNotificationEmails:
    """Tests for get_payment_notification_emails edge cases."""

    @pytest.mark.asyncio
    async def test_returns_normal_list(self):
        """Test that a normal list is returned as-is."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": ["admin1@test.com", "admin2@test.com"]
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == ["admin1@test.com", "admin2@test.com"]

    @pytest.mark.asyncio
    async def test_parses_comma_separated_string(self):
        """Test that comma-separated string is parsed into a list."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": "admin1@test.com, admin2@test.com, admin3@test.com"
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == ["admin1@test.com", "admin2@test.com", "admin3@test.com"]

    @pytest.mark.asyncio
    async def test_strips_whitespace_from_comma_separated_string(self):
        """Test that whitespace is stripped from comma-separated string values."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": "  admin1@test.com ,  admin2@test.com  "
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == ["admin1@test.com", "admin2@test.com"]

    @pytest.mark.asyncio
    async def test_filters_empty_strings_from_comma_separated(self):
        """Test that empty strings from comma-separated are filtered out."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": "admin1@test.com,,admin2@test.com,"
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == ["admin1@test.com", "admin2@test.com"]

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_empty_list(self):
        """Test that empty list returns empty list."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": []
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == []

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_non_list_non_string_type(self):
        """Test that non-list, non-string types return empty list."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": 12345
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == []

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_none_type(self):
        """Test that None type returns empty list."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": None
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == []

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_missing_key(self):
        """Test that missing payment_notification_emails key returns empty list."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "notification_email_enabled": True
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == []

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_empty_string(self):
        """Test that empty string returns empty list."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": ""
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == []

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_dict_type(self):
        """Test that dict type returns empty list."""
        from src.services.settings_service import SettingsService

        service = SettingsService()
        service.db = MagicMock()
        service.db.select = AsyncMock(return_value=[{
            "setting_value": {
                "notification": {
                    "payment_notification_emails": {"email": "admin@test.com"}
                }
            }
        }])

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()

            emails = await service.get_payment_notification_emails()

            assert emails == []


class TestWalletReceiptTemplateSeparation:
    """A golfer's own deposit and an admin credit must never share a receipt."""

    @pytest.mark.asyncio
    async def test_wallet_deposit_uses_deposit_template(self, notification_service):
        """A deposit notification must go out on the deposit template."""
        notification_service.db.select = AsyncMock(return_value=[{
            "id": "acc-1",
            "email": "golfer@test.com",
            "first_name": "Peter",
            "last_name": "Adeshina",
        }])
        notification_service._record_delivery = AsyncMock()

        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_wallet_deposit_receipt_email = AsyncMock(return_value=True)
            mock_email.send_wallet_credit_receipt_email = AsyncMock(return_value=True)

            await notification_service._send_email_notification(
                user_id="acc-1",
                notification_type="wallet_deposit",
                title="Deposit received",
                message="Your deposit was added to your wallet.",
                data={"payment_amount": "5000", "payment_method": "card"},
                action_url="/wallet",
                notification_id="notif-uuid",
            )

            mock_email.send_wallet_deposit_receipt_email.assert_awaited_once()
            mock_email.send_wallet_credit_receipt_email.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_wallet_credit_uses_credit_template(self, notification_service):
        """An admin credit must go out on the admin-credit template."""
        notification_service.db.select = AsyncMock(return_value=[{
            "id": "acc-1",
            "email": "golfer@test.com",
            "first_name": "Peter",
            "last_name": "Adeshina",
        }])
        notification_service._record_delivery = AsyncMock()

        with patch("src.services.notification.email_sender") as mock_email:
            mock_email.send_wallet_credit_receipt_email = AsyncMock(return_value=True)
            mock_email.send_wallet_deposit_receipt_email = AsyncMock(return_value=True)

            await notification_service._send_email_notification(
                user_id="acc-1",
                notification_type="wallet_credit",
                title="Wallet credited",
                message="Your wallet has been credited.",
                data={"payment_amount": "5000", "credited_by": "Admin"},
                action_url="/wallet",
                notification_id="notif-uuid",
            )

            mock_email.send_wallet_credit_receipt_email.assert_awaited_once()
            mock_email.send_wallet_deposit_receipt_email.assert_not_awaited()

    def test_deposit_template_differs_from_credit_template(self):
        """The deposit receipt must read as a deposit, not an admin credit."""
        from src.services.email import sender

        common = {
            "product_name": "TYB Golf",
            "support_id": "support@tyb.com",
            "support_email": "support@tyb.com",
            "team_name": "TYB",
            "image_tyb": "",
            "payment_amount": "5000",
            "new_balance": "5000",
            "payment_reference": "WALLET_1",
            "payment_date": "2026-09-30",
            "payment_status": "Successful",
            "payment_method": "card",
        }
        deposit = sender.jinja_env.get_template(
            "wallet_deposit_receipt.html"
        ).render(**common, first_name="Peter")
        credit = sender.jinja_env.get_template(
            "wallet_credit_receipt.html"
        ).render(**common, first_name="Peter", credited_by="Admin User")

        assert "Deposit Receipt" in deposit
        assert "Payment Method" in deposit
        # No admin attribution on a self-service deposit.
        assert "Credited By" not in deposit
        # The admin credit receipt keeps its admin attribution.
        assert "Credit Receipt" in credit
        assert "Credited By" in credit
