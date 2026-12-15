"""
Payment Repository
Handles all database interactions for the payment module.
"""
from typing import Any, Dict, List, Optional
from src import Database
from src.core.manager import BaseManager
from oguild.response import Error

class PaymentRepository(BaseManager):
    def __init__(self, db: Database):
        super().__init__(db)
    
    async def get_payment_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        result = await self.get_data("payment_accounts", filters={"id": account_id})
        return result
        
    async def get_payment_accounts(self, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        result = await self.get_data("payment_accounts", filters=filters)
        if isinstance(result, dict) and "data" in result:
            return result["data"]
        if isinstance(result, list):
            return result
        return [result] if result else []

    async def get_payment_account_allocations(self, payment_id: str) -> List[Dict[str, Any]]:
        return await self.db.select(
            "SELECT * FROM payment_account_allocations WHERE payment_id = $1",
            (payment_id,)
        )
    
    async def count_payment_account_allocations(self, account_id: str) -> int:
        res = await self.db.select(
            "SELECT COUNT(*) as count FROM payment_account_allocations WHERE payment_account_id = $1",
            (account_id,)
        )
        return res[0]["count"] if res else 0

    async def delete_payment_allocations(self, payment_id: str):
        await self.db.commit(
            "DELETE FROM payment_account_allocations WHERE payment_id = $1",
            (payment_id,)
        )

    async def get_split_rules(self, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        filters["page_size"] = 1000
        result = await self.get_data("payment_account_split_rules", filters=filters, enrich=True)
        if isinstance(result, dict) and "data" in result:
            return result["data"]
        if isinstance(result, list):
            return result
        return [result] if result else []

    async def get_split_rule(self, rule_id: str, enrich: bool = False) -> Optional[Dict[str, Any]]:
        res = await self.get_data("payment_account_split_rules", filters={"id": rule_id}, enrich=enrich)
        if isinstance(res, dict) and "data" in res:
             return res["data"][0] if res["data"] else None
        return res
    
    async def check_duplicate_split_rule(self, payment_type_id: str, payment_account_id: str) -> Optional[Dict[str, Any]]:
        result = await self.get_data(
            "payment_account_split_rules",
            filters={
                "payment_type_id": payment_type_id,
                "payment_account_id": payment_account_id,
            },
            enrich=False
        )
        if isinstance(result, dict) and "data" in result:
            return result["data"][0] if result["data"] else None
        if isinstance(result, list):
            return result[0] if result else None
        return result

    async def get_payment_Type(self, type_id: str) -> Optional[Dict[str, Any]]:
         res = await self.get_data("payment_types", filters={"id": type_id}, enrich=False)
         if isinstance(res, dict) and "data" in res:
             return res["data"][0] if res["data"] else None
         return res
