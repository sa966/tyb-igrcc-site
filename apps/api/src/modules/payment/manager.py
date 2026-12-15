"""
Payment Manager
Delegates to PaymentService.
"""
from typing import Any, Dict, List, Optional
from src import Database, database, logger
from src.core.manager import BaseManager
from .service import PaymentService

class PaymentAccountManager(BaseManager):
    """
    Manager for payment accounts - allows organizing payments into different accounts
    (membership, tee times, donations, etc.) with support for split payments.
    Acts as a facade for PaymentRepository and PaymentService.
    """

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.service = PaymentService(db)
        # Expose service methods directly or wrap them? 
        # Wrapping ensures existing calls work if they used manager methods.
        
    async def create_payment_account(self, data: Dict[str, Any], created_by: Optional[str] = None) -> Dict[str, Any]:
        return await self.service.create_payment_account(data, created_by)

    async def update_payment_account(self, account_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.update_payment_account(account_id, data)

    async def get_payment_accounts(self, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        result = await self.service.get_payment_accounts(filters)
        return {"data": result, "meta": {}}

    async def get_account_statements(self, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        # Return dict wrapping data to match router expectation (if router expects similar structure)
        # Actually router just does serialize_response(result.get("data", ...))
        # But wait, test checks for "data" key in response.
        # Router: return Ok(data=serialize_response(result.get("data", []))) implies manager returns dict with data list.
        # Service returns List. So wrap it.
        result = await self.service.get_account_statements(filters)
        return {"data": result, "meta": {}}

    async def sync_paystack_subaccount(self, account_id: str, force: bool = True) -> Dict[str, Any]:
        return await self.service.sync_paystack_subaccount(account_id, force)

    async def get_payment_allocations(self, payment_id: str) -> List[Dict[str, Any]]:
        return await self.service.get_payment_allocations(payment_id)

    async def get_account_summary(self, account_id: str, filters: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.get_account_summary(account_id, filters)

    async def get_payment_account(self, account_id: str) -> Dict[str, Any]:
        return await self.service.get_payment_account(account_id)

    async def delete_payment_account(self, account_id: str, force: bool = False) -> Dict[str, Any]:
        return await self.service.delete_payment_account(account_id, force)

    async def allocate_payment_to_accounts(self, payment_id: str, allocations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return await self.service.allocate_payment_to_accounts(payment_id, allocations)

    async def get_split_rules(self, payment_type_id: Optional[str] = None, is_active: Optional[bool] = True, group_by: Optional[str] = None) -> Any:
        return await self.service.get_split_rules(payment_type_id, is_active, group_by)

    async def delete_split_rule(self, rule_id: str) -> Dict[str, Any]:
        return await self.service.delete_split_rule(rule_id)

    async def update_split_rule(self, rule_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.update_split_rule(rule_id, data)

    async def create_or_update_split_rules(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.create_or_update_split_rules(data)

    async def get_default_allocations_for_payment_type(
        self, payment_type_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get default payment allocations based on split rules for a payment type.
        """
        return await self.service.get_default_allocations_for_payment_type(payment_type_id)


async def sync_payment_accounts():
    """
    Sync payment accounts to Paystack (Background Task).
    """
    try:
        # Placeholder logic
        # manager = PaymentAccountManager(database)
        # await manager.service.sync_all_accounts()
        logger.info("Payment accounts sync task started (placeholder)")
    except Exception as e:
        logger.error(f"Failed to sync payment accounts: {e}")
