"""
Payment Utility Functions
"""
from typing import Any, Dict, List, Optional

def calculate_split_allocation(total_amount: float, allocations: List[Dict[str, Any]]) -> List[float]:
    """
    Calculates the exact amount for each allocation, handling rounding.
    The last allocation receives the remainder to ensure sum equals total.
    """
    allocation_amounts = []
    total_allocated = 0.0
    
    for i, alloc in enumerate(allocations):
        percentage = float(alloc.get("allocation_percentage", 0))
        # Logic: amount = (total * pct) / 100
        raw_amount = (total_amount * percentage) / 100.0
        
        if i < len(allocations) - 1:
            rounded = round(raw_amount, 2)
        else:
            # Last item gets the remainder
            rounded = round(total_amount - total_allocated, 2)
            
        allocation_amounts.append(rounded)
        total_allocated += rounded
        
    return allocation_amounts

def sort_split_rules(rule: Dict[str, Any]) -> tuple:
    """
    Sort key for split rules: PaymentTypeCode, -Priority, CreatedAt.
    """
    payment_type_code = rule.get("payment_type_code") or ""
    if not payment_type_code and rule.get("payment_type"):
        payment_type_code = rule["payment_type"].get("code") or ""
        
    return (
        payment_type_code,
        -float(rule.get("priority", 0)),
        rule.get("created_at") or ""
    )

async def group_split_rules(rules: List[Dict[str, Any]], group_by: str, repository) -> List[Dict[str, Any]]:
    """
    Groups split rules by 'split_code' or 'payment_type'.
    """
    grouped = {}
    group_by_lower = group_by.lower()
    
    for rule in rules:
        if group_by_lower == "split_code":
            key = rule.get("paystack_split_code") or "no_split_code"
        elif group_by_lower == "payment_type":
            pt = rule.get("payment_type")
            if pt:
                key = pt.get("id") or pt.get("code") or "unknown"
            else:
                key = rule.get("payment_type_id") or "unknown"
        else:
            return rules # Fallback
            
        if key not in grouped:
            grouped[key] = []
        grouped[key].append(rule)
        
    result_list = []
    for key, group_rules in grouped.items():
        group_item = {
            "group_key": key,
            "rules": group_rules,
            "count": len(group_rules)
        }
        
        if group_by_lower == "split_code":
            group_item["split_code"] = key
        elif group_by_lower == "payment_type":
             # Try to get payment type info from first rule
             first = group_rules[0]
             if first.get("payment_type"):
                 group_item["payment_type"] = first["payment_type"]
             elif first.get("payment_type_id"):
                 pt = await repository.get_payment_Type(first["payment_type_id"])
                 group_item["payment_type"] = pt
                 
        result_list.append(group_item)
        
    return result_list
