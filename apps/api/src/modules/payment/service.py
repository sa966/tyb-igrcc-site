"""
Payment Service
Handles business logic for the payment module.
"""
from typing import Any, Dict, List, Optional
from src import Database, logger
from src.core.manager import BaseManager
from .repository import PaymentRepository
from .util import calculate_split_allocation, sort_split_rules, group_split_rules
from src.services.payment import PaystackService
from oguild.response import Error


class PaymentService(BaseManager):
    def __init__(self, db: Database):
        super().__init__(db)
        self.repository = PaymentRepository(db)
        self.paystack = PaystackService()

    async def _check_paystack_sync_status(self, account: Dict[str, Any]) -> bool:
        subaccount_code = account.get("paystack_subaccount_code")
        if not subaccount_code:
            return False

        try:
            subaccount_data = await self.paystack.get_subaccount(subaccount_code)
            if not subaccount_data:
                logger.warning(f"Subaccount {subaccount_code} returned empty data")
                return False

            returned_code = subaccount_data.get("subaccount_code")
            if returned_code and returned_code != subaccount_code:
                return False

            return subaccount_data.get("active", False)
        except Exception as e:
            logger.debug(f"Error checking Paystack subaccount {subaccount_code}: {e}")
            return False

    async def create_payment_account(self, data: Dict[str, Any], created_by: Optional[str] = None) -> Dict[str, Any]:
        account_name = data.get("account_name", "").strip()
        data["created_by"] = created_by

        if not account_name:
            raise Error("Account name is required", 400)

        # Create Paystack subaccount FIRST if bank info provided.
        # This way, if Paystack rejects the bank details, we fail immediately
        # and nothing is created locally.
        if data.get("account_number") and data.get("bank_code"):
            subaccount = await self.paystack.create_subaccount(
                business_name=data["account_name"],
                bank_code=str(data["bank_code"]).strip(),
                account_number=str(data["account_number"]).strip(),
                description=data.get("description") or f"Payment account: {data['account_name']}"
            )
            data["paystack_subaccount_code"] = subaccount.get("subaccount_code")
            data["paystack_subaccount_id"] = str(subaccount.get("id"))

        # Create account in DB (includes paystack_subaccount_code if Paystack succeeded)
        result = await self.create_data("payment_accounts", data)
        account_result = result[0] if isinstance(result, list) else result
        return account_result

    async def _create_paystack_subaccount(self, account: Dict[str, Any], data: Dict[str, Any]):
        subaccount = await self.paystack.create_subaccount(
            business_name=data["account_name"],
            bank_code=str(data["bank_code"]).strip(),
            account_number=str(data["account_number"]).strip(),
            description=data.get("description") or f"Payment account: {data['account_name']}"
        )
        
        await self.update_data(
            "payment_accounts",
            account["id"],
            {
                "paystack_subaccount_code": subaccount.get("subaccount_code"),
                "paystack_subaccount_id": str(subaccount.get("id"))
            }
        )
        account["paystack_subaccount_code"] = subaccount.get("subaccount_code")
        account["paystack_subaccount_id"] = str(subaccount.get("id"))

    async def update_payment_account(self, account_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        account = await self.repository.get_payment_account(account_id)
        if not account:
            raise Error("Payment account not found", 404)

        # If bank details are being updated, sync with Paystack
        # Create a new subaccount on Paystack with the updated details
        if data.get("account_number") and data.get("bank_code"):
            has_existing_subaccount = bool(account.get("paystack_subaccount_code"))

            subaccount = await self.paystack.create_subaccount(
                business_name=data.get("account_name") or account["account_name"],
                bank_code=str(data["bank_code"]).strip(),
                account_number=str(data["account_number"]).strip(),
                description=data.get("description") or account.get("description") or f"Payment account: {data.get('account_name') or account['account_name']}"
            )
            data["paystack_subaccount_code"] = subaccount.get("subaccount_code")
            data["paystack_subaccount_id"] = str(subaccount.get("id"))

            # Deactivate old subaccount on Paystack if one existed
            if has_existing_subaccount:
                try:
                    await self.paystack.update_subaccount(
                        account["paystack_subaccount_code"],
                        active=False,
                    )
                except Exception as e:
                    logger.warning(
                        "Failed to deactivate old Paystack subaccount %s: %s",
                        account["paystack_subaccount_code"],
                        e,
                    )

        await self.update_data("payment_accounts", account_id, data)
        return await self.get_payment_account(account_id)

    async def get_payment_account(self, account_id: str) -> Dict[str, Any]:
        account = await self.repository.get_payment_account(account_id)
        if not account:
            raise Error("Payment account not found", 404)
        
        account["is_synced_to_paystack"] = await self._check_paystack_sync_status(account)
        return account

    async def get_payment_accounts(self, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        accounts = await self.repository.get_payment_accounts(filters)
        for acc in accounts:
            acc["is_synced_to_paystack"] = await self._check_paystack_sync_status(acc)
        return accounts

    async def delete_payment_account(self, account_id: str, force: bool = False) -> Dict[str, Any]:
        account = await self.repository.get_payment_account(account_id)
        if not account:
            raise Error("Payment account not found", 404)
            
        if not force:
            count = await self.repository.count_payment_account_allocations(account_id)
            if count > 0:
                raise Error("Cannot delete account with allocations. Use force=true.", 400)

        subaccount_code = account.get("paystack_subaccount_code")
        if subaccount_code:
            try:
                await self.paystack.update_subaccount(subaccount_code, active=False)
            except Exception as e:
                logger.warning(
                    "Failed to deactivate Paystack subaccount %s during account deletion: %s",
                    subaccount_code,
                    e,
                )

        await self.delete_data("payment_accounts", account_id)
        return {"id": account_id, "deleted": True}

    async def allocate_payment_to_accounts(self, payment_id: str, allocations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        # Using a lock or ensuring atomic transaction is better handled by DB transaction for race conditions within a single instance.
        # For distributed systems, might need distributed lock. Assuming single instance or DB consistency sufficient for now.
        async with self.db.transaction():
             payment = await self.get_data("payments", filters={"id": payment_id}, enrich=False)
             if not payment:
                 raise Error("Payment not found", 404)
             
             payment_amount = float(payment.get("amount", 0))
             
             # Validate total percentage
             total_pct = sum(float(a.get("allocation_percentage", 0)) for a in allocations)
             if abs(total_pct - 100.0) > 0.01:
                 raise Error(f"Total allocation must be 100%. Got {total_pct}%", 400)
                 
             # Validate accounts exist and no dups
             account_ids = [a.get("payment_account_id") for a in allocations]
             if len(account_ids) != len(set(account_ids)):
                 raise Error("Duplicate payment accounts in allocations", 400)
                 
             for aid in account_ids:
                 if not await self.repository.get_payment_account(aid):
                     raise Error(f"Payment account {aid} not found", 404)
            
             # Clear existing
             await self.repository.delete_payment_allocations(payment_id)
             
             # Calculate amounts
             allocation_amounts = calculate_split_allocation(payment_amount, allocations)
             
             created_allocations = []
             for i, alloc in enumerate(allocations):
                 data = {
                     "payment_id": payment_id,
                     "payment_account_id": alloc.get("payment_account_id"),
                     "allocation_amount": allocation_amounts[i],
                     "allocation_percentage": float(alloc.get("allocation_percentage", 0)),
                     "is_primary": alloc.get("is_primary", False),
                     "notes": alloc.get("notes")
                 }
                 res = await self.create_data("payment_account_allocations", data)
                 created_allocations.append(res[0] if isinstance(res, list) else res)
                 
             return created_allocations

    async def get_split_rules(self, payment_type_id: Optional[str] = None, is_active: Optional[bool] = True, group_by: Optional[str] = None) -> Any:
        filters = {}
        if payment_type_id: filters["payment_type_id"] = payment_type_id
        if is_active is not None: filters["is_active"] = is_active
        
        rules = await self.repository.get_split_rules(filters)
        
        # Enrich if needed (though repository enrich=True gets DB relations, further processing might be needed)
        # The complex enrichment logic from manager.py seems to handle cases where enrich=True didn't fully work or needed more data.
        # I'll rely on repository join (enrich=True) primarily, but keep fallback manual enrichment if vital.
        # For now, let's assume `enrich=True` returns the joined objects `payment_account` and `payment_type`.
        
        enriched_rules = []
        for rule in rules:
             # Manual enrichment fallback if DB join missed (as seen in manager.py) across tables
             if not rule.get("payment_account") and rule.get("payment_account_id"):
                 rule["payment_account"] = await self.repository.get_payment_account(rule["payment_account_id"])
             
             if not rule.get("payment_type") and rule.get("payment_type_id"):
                 rule["payment_type"] = await self.repository.get_payment_Type(rule["payment_type_id"])
                 
             # Flat fields
             if rule.get("payment_account"):
                 rule["account_name"] = rule["payment_account"].get("account_name")
             if rule.get("payment_type"):
                 rule["payment_type_name"] = rule["payment_type"].get("name")
                 rule["payment_type_code"] = rule["payment_type"].get("code")
                 
             enriched_rules.append(rule)
             
        enriched_rules.sort(key=sort_split_rules)
        
        if group_by:
            # Need to implement grouping logic (helper in util?)
            # I'll implement a simplified version here or call util
            return await group_split_rules(enriched_rules, group_by, self.repository)
            
        return enriched_rules

    async def get_default_allocations_for_payment_type(
        self, payment_type_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get default payment allocations based on split rules for a payment type.
        Returns allocation entries that can be used with allocate_payment_to_accounts.
        """
        split_rules = await self.get_split_rules(payment_type_id=payment_type_id, is_active=True)
        
        if not split_rules:
            return []

        self._validate_split_rules_are_usable(split_rules)

        allocations = []
        for rule in split_rules:
            allocations.append({
                "payment_account_id": rule.get("payment_account_id"),
                "allocation_percentage": rule.get("split_percentage", 0),
                "is_primary": rule.get("is_primary", False),
            })

        return allocations

    def _validate_split_rules_are_usable(self, split_rules: List[Dict[str, Any]]) -> None:
        active_rules = [rule for rule in split_rules if rule.get("is_active", True)]
        if not active_rules:
            return

        total_percentage = sum(
            float(rule.get("split_percentage", 0)) for rule in active_rules
        )
        if abs(total_percentage - 100.0) > 0.01:
            raise Error(
                f"Active split rules for this payment type must total 100%. Got {total_percentage}%",
                400,
            )

        primary_count = sum(1 for rule in active_rules if rule.get("is_primary"))
        if primary_count != 1:
            raise Error(
                f"Active split rules for this payment type must have exactly one primary rule. Got {primary_count}",
                400,
            )

    async def _normalize_and_validate_split_allocations(
        self, payment_type_id: str, allocations: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        if not payment_type_id:
            raise Error("payment_type_id is required", 400)

        payment_type = await self.repository.get_payment_Type(payment_type_id)
        if not payment_type:
            raise Error("Payment type not found", 404)
        if payment_type.get("is_active") is False:
            raise Error("Payment type is inactive", 400)

        if not isinstance(allocations, list) or not allocations:
            raise Error("At least one allocation is required", 400)

        normalized = []
        account_ids = set()
        total_percentage = 0.0
        primary_count = 0

        for index, allocation in enumerate(allocations, start=1):
            if not isinstance(allocation, dict):
                raise Error(f"Allocation {index} must be an object", 400)

            payment_account_id = allocation.get("payment_account_id")
            if not payment_account_id:
                raise Error(f"Allocation {index} requires payment_account_id", 400)

            if payment_account_id in account_ids:
                raise Error("Duplicate payment account in split rules", 400)
            account_ids.add(payment_account_id)

            account = await self.repository.get_payment_account(payment_account_id)
            if not account:
                raise Error(f"Payment account {payment_account_id} not found", 404)
            if account.get("is_active") is False:
                raise Error(f"Payment account {payment_account_id} is inactive", 400)

            percentage = allocation.get(
                "split_percentage", allocation.get("allocation_percentage")
            )
            if percentage is None:
                raise Error(f"Allocation {index} requires split_percentage", 400)

            try:
                split_percentage = float(percentage)
            except (TypeError, ValueError):
                raise Error("Split percentage must be a number", 400)

            if split_percentage <= 0 or split_percentage > 100:
                raise Error("Split percentage must be greater than 0 and at most 100", 400)

            is_primary = bool(allocation.get("is_primary", False))
            if is_primary:
                primary_count += 1

            rule = dict(allocation)
            rule["payment_type_id"] = payment_type_id
            rule["payment_account_id"] = payment_account_id
            rule["split_percentage"] = split_percentage
            rule["is_primary"] = is_primary
            rule.setdefault("is_active", True)
            normalized.append(rule)
            total_percentage += split_percentage

        if abs(total_percentage - 100.0) > 0.01:
            raise Error(
                f"Total split percentage must equal 100%. Got {total_percentage}%",
                400,
            )

        if primary_count > 1:
            raise Error("Only one split rule can be marked as primary", 400)

        if primary_count == 0:
            normalized[0]["is_primary"] = True

        return normalized

    async def _validate_existing_active_split_total(
        self, payment_type_id: str, updated_rule: Dict[str, Any]
    ) -> None:
        rules = await self.repository.get_split_rules(
            {"payment_type_id": payment_type_id, "is_active": True}
        )
        merged_rules = []
        updated_rule_id = str(updated_rule.get("id")) if updated_rule.get("id") else None

        for rule in rules:
            if str(rule.get("id")) == updated_rule_id:
                merged_rules.append(updated_rule)
            else:
                merged_rules.append(rule)

        if updated_rule_id and not any(str(rule.get("id")) == updated_rule_id for rule in rules):
            merged_rules.append(updated_rule)

        self._validate_split_rules_are_usable(merged_rules)

    async def _sync_paystack_split_for_rules(
        self, payment_type_id: str, rules: List[Dict[str, Any]]
    ) -> str:
        """
        Create a Paystack split configuration for the given rules.
        Raises an error if any account lacks a Paystack subaccount or if Paystack rejects the split.
        """
        subaccounts = []
        for rule in rules:
            account = await self.repository.get_payment_account(rule["payment_account_id"])
            subaccount_code = account.get("paystack_subaccount_code") if account else None
            if not subaccount_code:
                raise Error(
                    f"Payment account {rule['payment_account_id']} has no Paystack subaccount. "
                    "Sync the account to Paystack first before using it in split rules.",
                    400,
                )

            subaccounts.append(
                {
                    "subaccount": subaccount_code,
                    "share": float(rule["split_percentage"]),
                }
            )

        split = await self.paystack.create_split(
            name=f"Payment type {payment_type_id}",
            type="percentage",
            currency="NGN",
            subaccounts=subaccounts,
        )
        split_code = split.get("split_code")
        if not split_code:
            raise Error(
                f"Paystack split creation for payment type {payment_type_id} returned no split_code",
                500,
            )
        return split_code

    async def update_split_rule(self, rule_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        rule = await self.repository.get_split_rule(rule_id)
        if not rule: raise Error("Split rule not found", 404)

        if "split_percentage" in data:
            if not (0 <= float(data["split_percentage"]) <= 100):
                raise Error("Percentage must be 0-100", 400)

        # Helper method for validation could be extracted
        if "payment_account_id" in data:
            if not await self.repository.get_payment_account(data["payment_account_id"]):
                 raise Error("Payment account not found", 404)
                 
            # Check duplicates
            dup = await self.repository.check_duplicate_split_rule(
                rule.get("payment_type_id"), data["payment_account_id"]
            )
            if dup and str(dup["id"]) != str(rule_id):
                raise Error("Duplicate split rule", 400)

        proposed = {**rule, **data, "id": rule_id}
        await self._validate_existing_active_split_total(
            rule["payment_type_id"], proposed
        )

        await self.update_data("payment_account_split_rules", rule_id, data)

        # Best-effort Paystack sync: try to update the Paystack split,
        # but always proceed with local update regardless.
        if "split_percentage" in data or "payment_account_id" in data:
            try:
                payment_type_id = rule.get("payment_type_id")
                all_rules = await self.repository.get_split_rules(
                    {"payment_type_id": payment_type_id, "is_active": True}
                )
                if all_rules:
                    new_split_code = await self._sync_paystack_split_for_rules(
                        payment_type_id, all_rules
                    )
                    for r in all_rules:
                        await self.repository.update_data(
                            "payment_account_split_rules",
                            r["id"],
                            {"paystack_split_code": new_split_code},
                        )
            except Exception as e:
                logger.warning(
                    "Paystack split sync failed during update of rule %s: %s",
                    rule_id,
                    e,
                )

        updated = await self.repository.get_split_rule(rule_id, enrich=True)
        return updated

    async def delete_split_rule(self, rule_id: str) -> Dict[str, Any]:
        rule = await self.repository.get_split_rule(rule_id)
        if not rule: raise Error("Rule not found", 404)

        await self._validate_existing_active_split_total(
            rule["payment_type_id"], {**rule, "id": rule_id, "is_active": False}
        )

        # Best-effort Paystack cleanup: try to sync remaining rules or deactivate
        # the old split, but always proceed with local delete regardless.
        old_split_code = rule.get("paystack_split_code")
        if old_split_code:
            try:
                remaining_rules = await self.repository.get_split_rules(
                    {"payment_type_id": rule["payment_type_id"], "is_active": True}
                )

                if remaining_rules:
                    # Deactivate old split (best-effort) and create new one
                    try:
                        await self.paystack.update_split(old_split_code, active=False)
                    except Exception:
                        pass

                    new_split_code = await self._sync_paystack_split_for_rules(
                        rule["payment_type_id"], remaining_rules
                    )
                    for r in remaining_rules:
                        await self.repository.update_data(
                            "payment_account_split_rules",
                            r["id"],
                            {"paystack_split_code": new_split_code},
                        )
                else:
                    await self.paystack.update_split(old_split_code, active=False)
            except Exception as e:
                logger.warning(
                    "Paystack split sync failed during deletion of rule %s: %s",
                    rule_id,
                    e,
                )

        await self.delete_data("payment_account_split_rules", rule_id)
        return {"id": rule_id, "deleted": True}

    async def create_or_update_split_rules(self, data: Dict[str, Any]) -> Dict[str, Any]:
        # Using Transaction
        async with self.db.transaction():
            payment_type_id = data.get("payment_type_id")
            allocations = data.get("allocations") or data.get("rules") or []
            allocations = await self._normalize_and_validate_split_allocations(
                payment_type_id, allocations
            )

            existing_rules = await self.repository.get_split_rules(
                {"payment_type_id": payment_type_id}
            )
            incoming_account_ids = {
                rule["payment_account_id"] for rule in allocations
            }

            # Treat this endpoint as replacement for the payment type's split set.
            for existing_rule in existing_rules:
                if existing_rule.get("payment_account_id") not in incoming_account_ids:
                    await self.repository.delete_data(
                        "payment_account_split_rules", existing_rule["id"]
                    )

            saved_rules = []
            for rule in allocations:
                existing = await self.repository.check_duplicate_split_rule(payment_type_id, rule["payment_account_id"])
                if existing:
                    await self.repository.update_data("payment_account_split_rules", existing["id"], rule)
                    saved_rules.append({**existing, **rule, "id": existing["id"]})
                else:
                    created = await self.repository.create_data("payment_account_split_rules", rule)
                    saved_rules.append(created[0] if isinstance(created, list) else created)

            split_code = await self._sync_paystack_split_for_rules(
                payment_type_id, saved_rules
            )
            if split_code:
                for rule in saved_rules:
                    await self.repository.update_data(
                        "payment_account_split_rules",
                        rule["id"],
                        {"paystack_split_code": split_code},
                    )

        return {"success": True, "message": "Split rules updated successfully"}

    async def get_payment_allocations(self, payment_id: str) -> List[Dict[str, Any]]:
        return await self.repository.get_payment_account_allocations(payment_id)

    async def sync_paystack_subaccount(self, account_id: str, force: bool = True) -> Dict[str, Any]:
        account = await self.repository.get_payment_account(account_id)
        if not account:
            raise Error("Payment account not found", 404)
            
        if not force and account.get("paystack_subaccount_code"):
             synced = await self._check_paystack_sync_status(account)
             if synced:
                 return {"message": "Account already synced", "id": account["id"]}

        if not account.get("account_number") or not account.get("bank_code"):
            raise Error("Account number and bank code required", 400)
            
        await self._create_paystack_subaccount(account, account)
        return {"message": "Subaccount synced successfully", "id": account["id"]}

    async def get_account_statements(self, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Credits into payment accounts (each allocation is a credit), filtered
        by account, payment type and the period window the router resolved."""
        filters = filters or {}
        conditions: List[str] = []
        params: List[Any] = []
        idx = 1
        if filters.get("account_id"):
            conditions.append(f"aa.payment_account_id = ${idx}")
            params.append(str(filters["account_id"]))
            idx += 1
        if filters.get("payment_type_id"):
            conditions.append(f"p.payment_type_id = ${idx}")
            params.append(str(filters["payment_type_id"]))
            idx += 1
        if filters.get("start_date"):
            conditions.append(f"aa.created_at >= ${idx}::timestamptz")
            params.append(filters["start_date"])
            idx += 1
        if filters.get("end_date"):
            conditions.append(f"aa.created_at <= ${idx}::timestamptz")
            params.append(filters["end_date"])
            idx += 1
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        rows = await self.db.select(
            f"""
            SELECT aa.id, aa.created_at, aa.allocation_amount, aa.allocation_percentage,
                   aa.notes, aa.payment_account_id, aa.payment_id,
                   p.reference AS payment_reference, p.method, p.status
            FROM payment_account_allocations aa
            JOIN payments p ON p.id = aa.payment_id
            {where}
            ORDER BY aa.created_at DESC
            """,
            tuple(params),
        )

        return [
            {
                "id": r.get("id"),
                "date": r.get("created_at"),
                "amount": r.get("allocation_amount"),
                "allocation_percentage": r.get("allocation_percentage"),
                "description": r.get("notes") or f"Allocation from payment {r.get('payment_id')}",
                "type": "credit",
                "account_id": r.get("payment_account_id"),
                "payment_reference": r.get("payment_reference"),
                "payment_method": r.get("method"),
                "payment_status": r.get("status"),
            }
            for r in (rows or [])
        ]

    async def get_account_summary(self, account_id: str, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        account = await self.repository.get_payment_account(account_id)
        if not account:
            raise Error("Payment account not found", 404)

        filters = filters or {}
        conditions = ["aa.payment_account_id = $1", "lower(p.status) = 'completed'"]
        params: List[Any] = [str(account_id)]
        idx = 2
        if filters.get("start_date"):
            conditions.append(f"aa.created_at >= ${idx}::timestamptz")
            params.append(filters["start_date"])
            idx += 1
        if filters.get("end_date"):
            conditions.append(f"aa.created_at <= ${idx}::timestamptz")
            params.append(filters["end_date"])
            idx += 1

        rows = await self.db.select(
            f"""
            SELECT COALESCE(SUM(aa.allocation_amount), 0) AS total_credits,
                   COUNT(*) AS transaction_count
            FROM payment_account_allocations aa
            JOIN payments p ON p.id = aa.payment_id
            WHERE {' AND '.join(conditions)}
            """,
            tuple(params),
        )
        row = rows[0] if rows else {}
        total_credits = float(row.get("total_credits") or 0)
        count = int(row.get("transaction_count") or 0)
        # Payment accounts are Paystack sub-accounts credited by allocations;
        # outflows settle on Paystack's side and aren't tracked per-account
        # here, so debits are 0 and the balance is total credited.
        return {
            "account_id": account_id,
            "total_credits": total_credits,
            "total_debits": 0.0,
            "balance": total_credits,
            "transaction_count": count,
        }
