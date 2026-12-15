from typing import Any, Dict, List, Optional

from src import Database, database
from src.core.manager import BaseManager
from src.modules.tee_time.service import TeeTimeService


class TeeTimeManager(BaseManager):

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.service = TeeTimeService(db)

    async def get_data(
        self,
        table,
        filters: dict = None,
        columns: list = None,
        *,
        enrich: bool = True,
        **kwargs,
    ):
        """
        Override get_data to handle tee_times with proper sorting by date and time via Service.
        """
        if table == "tee_times":
            # Delegate to service for complex filtering
            # Note: columns arg supports basic selection, but service might fetch specific fields.
            # Ideally simply pass filters.
            response = await self.service.get_tee_times(filters)
            
            # Re-apply enrichment if requested, using BaseManager's method
            if enrich and response and response.get("data"):
                response["data"] = await self.enrich_references(response["data"])
            return response

        return await super().get_data(
            table, filters, columns, enrich=enrich, **kwargs
        )

    async def send_upcoming_tee_time_reminders(self) -> Dict[str, Any]:
        return await self.service.send_upcoming_tee_time_reminders()

    async def get_account_bookings(self, filters: dict | None = None):
        return await self.service.get_account_bookings(filters)

    async def is_member(self, account_id: str) -> bool:
        if not account_id:
            return False
        return await self.service.repository.check_active_membership(account_id)

    async def _is_member(self, account_id: str) -> bool:
        return await self.is_member(account_id)

    async def generate_tee_times(self, payload) -> Dict[str, Any]:
        return await self.service.generate_tee_times(payload)

    async def get_existing_generation_dates(
        self, start_date, end_date
    ) -> list:
        """Return distinct tee_dates that already have slots within a range."""
        return await self.service.get_existing_generation_dates(
            start_date, end_date
        )

    async def sync_pricing_to_settings(self) -> Dict[str, Any]:
        return await self.service.sync_pricing_to_settings()

    async def bulk_update_pricing(
        self, payload: Dict[str, Any], actor_id: Optional[str] = None
    ) -> Dict[str, Any]:
        return await self.service.bulk_update_pricing(payload, actor_id=actor_id)

    async def book_tee_time(
        self,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        await self.service.release_lapsed_holds_soon()
        return await self.service.book_tee_time(data)

    async def release_lapsed_holds_soon(self) -> None:
        await self.service.release_lapsed_holds_soon()

    async def release_unpaid_hold(self, booking_id: str, account_id: str) -> Dict[str, Any]:
        return await self.service.release_unpaid_hold(booking_id, account_id)

    async def get_booking_players(self, booking_id: str) -> List[Dict[str, Any]]:
        return await self.service.get_booking_players(booking_id)

    async def confirm_payment_and_booking(
        self,
        booking_id: str,
        provider: str = "paystack",
        receipt_data: Optional[str] = None,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.service.confirm_payment_and_booking(
            booking_id=booking_id,
            provider=provider,
            receipt_data=receipt_data,
            expected_bundle_id=expected_bundle_id,
            expected_product_id=expected_product_id,
        )

    async def cancel_tee_time_booking(
        self, booking_id: str, cancellation_reason: Optional[str] = None
    ) -> bool:
        return await self.service.cancel_tee_time_booking(booking_id, cancellation_reason)

    async def cleanup_expired_bookings(self) -> Dict[str, Any]:
        return await self.service.cleanup_expired_bookings()

    async def update_tee_time(
        self, tee_time_id: str, data: Dict[str, Any], actor_id: Optional[str] = None
    ) -> Dict[str, Any]:
        return await self.service.update_tee_time(tee_time_id, data, actor_id=actor_id)

    async def quote_tee_time(
        self,
        tee_time_id: str,
        account_id: Optional[str],
        players_count: int,
        players_input: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        await self.service.release_lapsed_holds_soon()
        return await self.service.quote_tee_time(
            tee_time_id, account_id, players_count, players_input
        )

    async def get_cancellation_quote(self, booking_id: str) -> Dict[str, Any]:
        return await self.service.get_cancellation_quote(booking_id)

    async def cancel_booking_with_policy(self, booking_id: str, **kwargs) -> Dict[str, Any]:
        return await self.service.cancel_booking_with_policy(booking_id, **kwargs)

    async def apply_closure(self, **kwargs) -> Dict[str, Any]:
        return await self.service.apply_closure(**kwargs)

    async def delete_tee_time(self, tee_time_id: str) -> Dict[str, Any]:
        return await self.service.delete_tee_time(tee_time_id)

    async def get_active_tee_time_bookings(
        self, account_id: str
    ) -> Dict[str, Any]:
        return await self.service.get_active_tee_time_bookings(account_id)

    async def get_next_tee_time_booking(
        self, account_id: str
    ) -> Dict[str, Any]:
        return await self.service.get_next_tee_time_booking(account_id)

    async def starter_book_tee_time(
        self,
        tee_time_id: str,
        payload: Dict[str, Any],
        created_by: str,
    ) -> Dict[str, Any]:
        return await self.service.starter_book_tee_time(
            tee_time_id=tee_time_id,
            payload=payload,
            created_by=created_by,
        )

    async def get_starter_bookings(
        self,
        identifier: Optional[str] = None,
        tee_date: Optional[str] = None,
        checked_in: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        return await self.service.get_starter_bookings(
            identifier=identifier,
            tee_date=tee_date,
            checked_in=checked_in,
        )

    async def starter_check_in_booking(
        self,
        booking_id: str,
        checked_in_by: str,
        notes: Optional[str] = None,
        force: bool = False,
        force_reason: Optional[str] = None,
        can_force: bool = False,
    ) -> Dict[str, Any]:
        return await self.service.starter_check_in_booking(
            booking_id=booking_id,
            checked_in_by=checked_in_by,
            notes=notes,
            force=force,
            force_reason=force_reason,
            can_force=can_force,
        )

    async def starter_collect_member_difference(
        self,
        booking_id: str,
        position: Any,
        collected_by: str,
        method: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.service.starter_collect_member_difference(
            booking_id=booking_id,
            position=position,
            collected_by=collected_by,
            method=method,
            note=note,
        )

    async def get_booking_settings(self) -> Dict[str, Any]:
        return await self.service.get_booking_settings()

    async def set_booking_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.set_booking_settings(updates)
