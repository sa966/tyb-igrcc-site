"""
Account Manager
"""
from typing import Any, Dict, List, Optional

from src import Database, database
from src.core.manager import BaseManager

from .repository import AccountRepository
from .service import AccountService


class AccountManager(BaseManager):
    """
    Manager for account functionality.
    Acts as a facade for AccountRepository and AccountService.
    """

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.repository = AccountRepository(db)
        self.service = AccountService(db)

    async def get_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        return await self.service.get_account(account_id)

    async def get_account_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        return await self.service.get_account_by_email(email)

    async def get_account_by_phone(self, phone_number: str) -> Optional[Dict[str, Any]]:
        return await self.service.get_account_by_phone(phone_number)

    async def get_membership_history(
        self, account_id: str, year: Optional[int] = None, limit: int = 10, offset: int = 0
    ) -> Dict[str, Any]:
        return await self.service.get_membership_history(account_id, year, limit, offset)

    async def get_account_profile(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_account_profile(account_id)

    async def update_account_profile(
        self,
        account_id: str,
        data: Dict[str, Any],
        allow_account_type_change: bool = False,
        allow_status_change: bool = False,
    ) -> Dict[str, Any]:
        return await self.service.update_account_profile(
            account_id,
            data,
            allow_account_type_change=allow_account_type_change,
            allow_status_change=allow_status_change,
        )

    async def create_account(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.create_account(data)

    async def get_my_connections(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_my_connections(account_id)

    async def get_account_statistics(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_account_statistics(account_id)

    async def add_connection(self, account_id: str, friend_id: str) -> Dict[str, Any]:
        return await self.service.add_connection(account_id, friend_id)

    async def get_connection_requests(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_connection_requests(account_id)

    async def accept_connection(self, account_id: str, connection_id: str) -> Dict[str, Any]:
        return await self.service.accept_connection(account_id, connection_id)

    async def decline_connection(self, account_id: str, connection_id: str) -> Dict[str, Any]:
        return await self.service.decline_connection(account_id, connection_id)

    async def remove_connection(self, account_id: str, friend_id: str) -> Dict[str, Any]:
        return await self.service.remove_connection(account_id, friend_id)

    async def get_round_invites(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_round_invites(account_id)

    async def get_my_rounds(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_my_rounds(account_id)

    async def get_my_equipment(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_my_equipment(account_id)

    async def add_equipment(
        self, account_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        return await self.service.add_equipment(account_id, data)

    async def get_my_bookings(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_my_bookings(account_id)

    async def get_account_gallery(self, filters: Dict[str, Any] = None) -> Dict[str, Any]:
        return await self.service.get_account_gallery(filters or {})

    async def set_gallery_image_as_profile(
        self, account_id: str, media_id: str
    ) -> Dict[str, Any]:
        return await self.service.set_gallery_image_as_profile(account_id, media_id)

    async def get_accounts_with_membership(
        self, filters: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        return await self.service.get_accounts_with_membership(filters or {})

    async def create_guest_account(self, guest_data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.create_guest_account(guest_data)

    async def invite_guest(
        self, email: str, invited_by: Optional[str] = None
    ) -> Dict[str, Any]:
        return await self.service.invite_guest(email, invited_by=invited_by)

    async def get_user_notifications(
        self, account_id: str, filters: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        return await self.service.get_user_notifications(account_id, filters or {})

    async def get_unread_notification_count(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_unread_notification_count(account_id)

    async def mark_notification_read(self, notification_id: str, account_id: str) -> Dict[str, Any]:
        return await self.service.mark_notification_read(notification_id, account_id)

    async def register_device_token(
        self,
        account_id: str,
        session_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return await self.service.register_device_token(account_id, session_id, payload)

    async def unregister_device_token(
        self,
        account_id: str,
        session_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return await self.service.unregister_device_token(account_id, session_id, payload)

    async def link_membership(self, account_id: str, tybid: str) -> Dict[str, Any]:
        return await self.service.link_membership(account_id, tybid)

    async def request_membership_sync_otp(
        self, account_id: str, tybid: str
    ) -> Dict[str, Any]:
        return await self.service.request_membership_sync_otp(account_id, tybid)

    async def resend_membership_sync_otp(
        self, account_id: str, tybid: str
    ) -> Dict[str, Any]:
        return await self.service.resend_membership_sync_otp(account_id, tybid)

    async def verify_membership_sync_otp(
        self, account_id: str, tybid: str, otp: str
    ) -> Dict[str, Any]:
        return await self.service.verify_membership_sync_otp(account_id, tybid, otp)

    async def list_membership_sync_requests(
        self, status: Optional[str] = None, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        return await self.service.list_membership_sync_requests(status, page, page_size)

    async def link_membership_by_staff(
        self,
        staff_account_id: str,
        account_id: str,
        tybid: str,
        review_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.service.link_membership_by_staff(
            staff_account_id=staff_account_id,
            account_id=account_id,
            tybid=tybid,
            review_note=review_note,
        )

    async def review_membership_sync_request(
        self, request_id: str, reviewer_account_id: str, action: str, review_note: Optional[str] = None
    ) -> Dict[str, Any]:
        return await self.service.review_membership_sync_request(
            request_id=request_id,
            reviewer_account_id=reviewer_account_id,
            action=action,
            review_note=review_note,
        )

    async def get_membership_sync_request(self, request_id: str) -> Dict[str, Any]:
        return await self.service.get_membership_sync_request(request_id)

    async def membership_record_preview(self, tybid: str) -> Dict[str, Any]:
        return await self.service.membership_record_preview(tybid)

    async def list_membership_link_candidates(self, account_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return await self.service.list_membership_link_candidates(account_id)

    async def dismiss_membership_link_candidate(
        self, staff_account_id: str, account_id: str, tybid: str
    ) -> Dict[str, Any]:
        return await self.service.dismiss_membership_link_candidate(staff_account_id, account_id, tybid)

    async def update_my_profile(self, account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.update_my_profile(account_id, payload)

    async def request_handicap_change(
        self, account_id: str, requested: Any, reason: Optional[str]
    ) -> Dict[str, Any]:
        return await self.service.request_handicap_change(account_id, requested, reason)

    async def list_my_handicap_requests(self, account_id: str) -> List[Dict[str, Any]]:
        return await self.service.list_my_handicap_requests(account_id)

    async def list_handicap_requests(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        return await self.service.list_handicap_requests(status)

    async def review_handicap_request(
        self, request_id: str, reviewer_id: str, approve: bool, note: Optional[str] = None
    ) -> Dict[str, Any]:
        return await self.service.review_handicap_request(request_id, reviewer_id, approve, note)
