import re
import secrets
from typing import Any, Dict, List, Optional

from src import Database


async def generate_tybid_batch(
    db: Database, member_data_list: List[Dict[str, Any]]
) -> List[str]:
    """
    Generate a batch of TYB IDs for the provided list of member data.
    Uses per-prefix sequential numbering (e.g. A001, B001, A002).
    """
    if not member_data_list:
        return []

    # 1. Group indices by prefix
    prefix_to_indices = {}
    for i, member in enumerate(member_data_list):
        first = (member.get("first_name") or "").strip()
        last = (member.get("last_name") or member.get("surname") or member.get("Surname") or member.get("Suname") or "").strip()
        middle = (member.get("middle_name") or "").strip()

        prefix = "X"
        clean_last = re.sub(r"[^A-Z]", "", (last or "").upper())
        if clean_last:
            prefix = clean_last[0]
        else:
            clean_first = re.sub(r"[^A-Z]", "", (first or "").upper())
            if clean_first:
                prefix = clean_first[0]
            else:
                clean_middle = re.sub(r"[^A-Z]", "", (middle or "").upper())
                if clean_middle:
                    prefix = clean_middle[0]
        
        prefix_to_indices.setdefault(prefix, []).append(i)

    tybids = [None] * len(member_data_list)

    # 2. For each prefix, get the next value from the counter table
    for prefix, indices in prefix_to_indices.items():
        count = len(indices)
        # Call the stored function to get the end of the batch
        res = await db.select("SELECT get_next_tybid_batch($1, $2)", [prefix, count])
        last_val = res[0]["get_next_tybid_batch"]
        
        # 3. Assign IDs in sequence
        for j, idx in enumerate(indices):
            seq_val = last_val - count + j + 1
            if seq_val < 1000:
                formatted_seq = f"{seq_val:03d}"
            else:
                formatted_seq = str(seq_val)
            
            tybids[idx] = f"{prefix}{formatted_seq}"

    return tybids


async def generate_membership_number_batch(
    db: Database, count: int
) -> List[str]:
    """
    Generate a batch of membership numbers.
    Format: TYB + 9 digit sequence.
    """
    if count == 0:
        return []

    query = (
        "SELECT nextval('membership_seq')::BIGINT FROM generate_series(1, $1)"
    )
    sequences = await db.select(query, [count])

    prefix = "TYB"
    numbers = []
    for row in sequences:
        seq_val = row["nextval"]
        # Format: TYB000000001
        formatted = f"{prefix}{seq_val:09d}"
        numbers.append(formatted)

    return numbers


def _clean_name_part(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())[:15]


async def generate_golfer_username_batch(
    db: Database, member_data_list: List[Dict[str, Any]]
) -> List[str]:
    """
    Generate unique usernames for a batch of members.
    """
    usernames = []
    base_usernames = []

    for member in member_data_list:
        first = _clean_name_part(member.get("first_name"))
        last = _clean_name_part(member.get("last_name"))
        middle = _clean_name_part(member.get("middle_name"))

        if first and last:
            base = f"{first}_{last}"
        elif first and middle:
            base = f"{first}_{middle}"
        elif middle and last:
            base = f"{middle}_{last}"
        elif first:
            base = first
        elif last:
            base = last
        elif middle:
            base = middle
        else:
            base = "golfer"

        base_usernames.append(base)

    final_usernames = []

    unique_bases = list(set(base_usernames))

    existing_res: List[Dict] = await db.select(
        "SELECT username FROM accounts WHERE username = ANY($1)",
        [unique_bases],
    )
    existing_set = {r["username"] for r in existing_res}

    allocated_set = set(existing_set)

    for base in base_usernames:
        candidate = base

        loop_count = 0
        while candidate in allocated_set:
            suffix = secrets.randbelow(9999)
            candidate = f"{base}_{suffix:04d}"
            loop_count += 1
            if loop_count > 10:
                candidate = f"{base}_{secrets.randbelow(99999999)}"

        allocated_set.add(candidate)
        final_usernames.append(candidate)

    return final_usernames
