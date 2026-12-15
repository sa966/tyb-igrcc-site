"""Feature flags (System Settings -> Feature flags), evaluated per phone.

The app sends a random id it keeps for the life of the install (the
"bucket"). Each flag hashes key + bucket to 0-99, so rollout 20 is a stable
20% of phones and raising it only adds phones; with variants, the phones that
are in are split evenly between them. The phone is remembered with the
account that last signed in on it, so targeting by player or account type
also works on the signed-out screens.

Every evaluation records the phone's "arm" (the variant, or on/off) for
eligible phones; results compare the arms on what those players then did
(signed in, created an account, booked, paid), from data the club already has.
"""

import math
import re
from typing import Any, Dict, List, Optional

from src.services.payment import PAYMENT_SUCCESS_STATUSES

BUCKET_ID = re.compile(r"^[a-z0-9]{8,64}$")
TARGETED_ARM = "targeted"


def _hash(text: str) -> int:
    """FNV-1a 32-bit over the characters (keys and bucket ids are ASCII)."""
    h = 0x811C9DC5
    for ch in text:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def _below(version: str, minimum: str) -> bool:
    try:
        a = [int(p) for p in version.split(".")]
        b = [int(p) for p in minimum.split(".")]
    except ValueError:
        return False
    width = max(len(a), len(b))
    return a + [0] * (width - len(a)) < b + [0] * (width - len(b))


def evaluate(
    flag: Dict[str, Any],
    bucket_id: str,
    account: Optional[Dict[str, Any]],
    platform: str,
    app_version: str,
) -> Dict[str, Any]:
    """{enabled, variant, arm}: arm is what results count (None = not part of
    the comparison: flag off, wrong platform/version/audience, or a player
    switched on by name)."""
    off = {"enabled": False, "variant": None, "arm": None}
    if not flag.get("enabled"):
        return off
    key = flag["key"]
    variants = flag.get("variants") or []
    variant = variants[_hash(f"{key}:variant:{bucket_id}") % len(variants)] if variants else None

    if account and str(account.get("id")) in {a.get("id") for a in flag.get("accounts") or []}:
        return {"enabled": True, "variant": variant, "arm": TARGETED_ARM}
    platforms = flag.get("platforms") or []
    if platforms and platform not in platforms:
        return off
    minimum = flag.get("min_app_version") or ""
    if minimum and (not app_version or _below(app_version, minimum)):
        return off
    account_types = flag.get("account_types") or []
    if account_types and (not account or account.get("account_type") not in account_types):
        return off

    if _hash(f"{key}:{bucket_id}") % 100 >= int(flag.get("rollout", 0)):
        # Eligible but outside the rollout: the comparison group for a plain flag.
        return {"enabled": False, "variant": None, "arm": None if variants else "off"}
    return {"enabled": True, "variant": variant, "arm": variant or "on"}


class FlagRepository:
    def __init__(self, db):
        self.db = db

    async def touch_device(
        self, bucket_id: str, account_id: Optional[str], platform: str, app_version: str
    ) -> Optional[Dict[str, Any]]:
        """Remember the phone (and who signed in on it last); returns that
        account's id and type, or None for a phone nobody has signed in on."""
        await self.db.commit(
            """
            INSERT INTO feature_flag_devices (bucket_id, account_id, platform, app_version)
            VALUES ($1, $2, NULLIF($3, ''), NULLIF($4, ''))
            ON CONFLICT (bucket_id) DO UPDATE SET
                account_id = COALESCE(EXCLUDED.account_id, feature_flag_devices.account_id),
                platform = COALESCE(EXCLUDED.platform, feature_flag_devices.platform),
                app_version = COALESCE(EXCLUDED.app_version, feature_flag_devices.app_version),
                last_seen_at = CURRENT_TIMESTAMP
            """,
            (bucket_id, account_id, platform[:16], app_version[:32]),
        )
        rows = await self.db.select(
            """
            SELECT a.id, a.account_type
            FROM feature_flag_devices d JOIN accounts a ON a.id = d.account_id
            WHERE d.bucket_id = $1
            """,
            (bucket_id,),
        )
        return {"id": str(rows[0]["id"]), "account_type": rows[0]["account_type"]} if rows else None

    async def record_arms(self, bucket_id: str, arms: Dict[str, str]) -> None:
        for flag_key, arm in arms.items():
            await self.db.commit(
                """
                INSERT INTO feature_flag_assignments (flag_key, bucket_id, arm)
                VALUES ($1, $2, $3) ON CONFLICT (flag_key, bucket_id) DO NOTHING
                """,
                (flag_key, bucket_id, arm),
            )

    async def results(self, flag_key: str) -> List[Dict[str, Any]]:
        """Per arm: phones, and how many of them then signed in, created an
        account, booked a tee time, or paid (after landing in the arm)."""
        return await self.db.select(
            """
            SELECT x.arm,
                   COUNT(*) AS phones,
                   COUNT(*) FILTER (WHERE EXISTS (
                       SELECT 1 FROM sessions s
                       WHERE s.account_id = d.account_id AND s.created_at >= x.created_at)) AS signed_in,
                   COUNT(*) FILTER (WHERE EXISTS (
                       SELECT 1 FROM accounts a
                       WHERE a.id = d.account_id AND a.created_at >= x.created_at)) AS signed_up,
                   COUNT(*) FILTER (WHERE EXISTS (
                       SELECT 1 FROM tee_time_bookings b
                       WHERE b.account_id = d.account_id AND b.booking_date >= x.created_at
                         AND COALESCE(b.booking_status, '') <> 'cancelled')) AS booked,
                   COUNT(*) FILTER (WHERE EXISTS (
                       SELECT 1 FROM payments p
                       WHERE p.created_by = d.account_id AND p.created_at >= x.created_at
                         AND LOWER(COALESCE(p.status, '')) = ANY($2::text[]))) AS paid,
                   MIN(x.created_at) AS since
            FROM feature_flag_assignments x
            JOIN feature_flag_devices d ON d.bucket_id = x.bucket_id
            WHERE x.flag_key = $1
            GROUP BY x.arm
            ORDER BY x.arm
            """,
            (flag_key, sorted(PAYMENT_SUCCESS_STATUSES)),
        )


def account_feature_enabled(flags_by_key: Dict[str, Dict[str, Any]], key: str, account: Dict[str, Any]) -> bool:
    """A feature for one account on the server (no phone involved, e.g. who
    gets a reminder): the account id stands in for the phone's bucket, so
    rollout %, account types and named players all apply."""
    from src.services.feature_catalog import FEATURES_BY_KEY

    flag = flags_by_key.get(key)
    if not flag:
        return bool(FEATURES_BY_KEY.get(key, {}).get("default"))
    bucket = "acct" + str(account.get("id", "")).replace("-", "")
    return evaluate(flag, bucket, account, "", "")["enabled"]


METRICS = ("signed_in", "signed_up", "booked", "paid")


def compare(rows: List[Dict[str, Any]], baseline: Optional[str]) -> List[Dict[str, Any]]:
    """Rates per arm, and for each metric whether the difference from the
    baseline arm is unlikely to be chance (two-proportion z-test, p < 0.05)."""
    arms = [
        {"arm": r["arm"], "phones": int(r["phones"]), "since": r.get("since"),
         **{m: int(r[m] or 0) for m in METRICS}}
        for r in rows if r["arm"] != TARGETED_ARM
    ]
    base = next((a for a in arms if a["arm"] == baseline), arms[0] if arms else None)
    for arm in arms:
        arm["rates"] = {m: (arm[m] / arm["phones"] if arm["phones"] else 0.0) for m in METRICS}
        arm["significant"] = {}
        if not base or arm is base:
            continue
        for m in METRICS:
            n1, n2 = base["phones"], arm["phones"]
            pooled = (base[m] + arm[m]) / (n1 + n2) if n1 + n2 else 0
            se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2)) if n1 and n2 and 0 < pooled < 1 else 0
            z = (arm["rates"][m] - base["rates"][m]) / se if se else 0
            arm["significant"][m] = abs(z) >= 1.96
    return arms
