"""
Notification categories, default templates and rendering.

Pure functions only (no DB) so they're cheap to unit test: which category a
notification type belongs to, the seeded template copy, and how a template
renders for one recipient on one day.
"""
import hashlib
import re
from datetime import date
from typing import Any, Dict, List, Optional

# Categories a golfer can tune in Settings -> Notifications. Order is the
# order the app lists them in.
CATEGORIES: List[Dict[str, str]] = [
    {
        "key": "bookings",
        "label": "Bookings & tee times",
        "description": "Booking confirmations, payment updates, tee-time reminders and nudges to book.",
    },
    {
        "key": "rounds",
        "label": "Rounds & scores",
        "description": "Round invitations, live scores and round summaries.",
    },
    {
        "key": "tournaments",
        "label": "Tournaments",
        "description": "Registrations, pairings and live leaderboards.",
    },
    {
        "key": "club_news",
        "label": "Club news",
        "description": "Announcements, events and offers from the club.",
    },
    {
        "key": "achievements",
        "label": "Achievements",
        "description": "Milestones and badges you unlock.",
    },
    {
        "key": "account",
        "label": "Account & payments",
        "description": "Membership, wallet and security. Some of these are always sent.",
    },
]
CATEGORY_KEYS = {c["key"] for c in CATEGORIES}

# Account/security notices can't be switched off: a golfer must always hear
# about their payments, wallet and membership.
ALWAYS_DELIVERED_CATEGORIES = {"account"}

# Category for a type that matches nothing below. It must be a category the
# golfer can switch off, so a new/marketing-ish type can never bypass their
# preferences by landing in the always-delivered "account" bucket.
FALLBACK_CATEGORY = "club_news"

# Exact-type mappings, checked before the prefixes below.
_TYPE_EXACT_CATEGORY = {
    "watch_companion_awareness": "club_news",
    "general": "club_news",
    "refund": "bookings",
    "system_maintenance": "account",
}

_TYPE_PREFIX_CATEGORY = [
    ("handicap_request", "account"),
    ("refund", "bookings"),
    ("tee_time", "bookings"),
    ("booking", "bookings"),
    ("round", "rounds"),
    ("score", "rounds"),
    ("live_score", "rounds"),
    ("connection", "rounds"),
    ("tournament", "tournaments"),
    ("club_news", "club_news"),
    ("achievement", "achievements"),
    ("membership", "account"),
    # Staff/ops alerts (Payment._notify_staff) -- never "club news".
    ("paystack", "account"),
    ("recurring_charge", "account"),
    ("apple_membership", "account"),
    ("wallet", "account"),
    ("payment", "account"),
    ("system", "account"),
    ("support", "account"),
]


def category_for_type(notification_type: Optional[str]) -> str:
    """Map a notification `type` (e.g. tee_time_reminder) to its category."""
    t = (notification_type or "").strip().lower()
    if t in _TYPE_EXACT_CATEGORY:
        return _TYPE_EXACT_CATEGORY[t]
    for prefix, category in _TYPE_PREFIX_CATEGORY:
        if t.startswith(prefix):
            return category
    return FALLBACK_CATEGORY


TONES = ["friendly", "playful", "competitive", "motivational", "weekend", "short", "formal", "pidgin"]

DEFAULT_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "booking_nudge": {
        "key": "booking_nudge",
        "category": "bookings",
        "name": "Daily nudge to book",
        "channels": {"push": True, "in_app": True, "email": False},
        "variants": [
            {
                "tone": "friendly",
                "title": "Fancy a round, {{first_name}}?",
                "body": "The course is looking great. Grab a tee time while the good slots are still open.",
            },
            {
                "tone": "playful",
                "title": "Your clubs miss you ⛳",
                "body": "They've been in the bag all week, {{first_name}}. Book a tee time and let them out.",
            },
            {
                "tone": "competitive",
                "title": "Someone's lowering their handicap…",
                "body": "…and it could be you. Book a round and get back on the leaderboard.",
            },
            {
                "tone": "motivational",
                "title": "Every great round starts with a booking",
                "body": "Make {{day}} the day you play your best golf. Tee times are open.",
            },
            {
                "tone": "weekend",
                "title": "The weekend's coming, {{first_name}}",
                "body": "Weekend tee times go fast. Lock in yours now.",
            },
            {
                "tone": "short",
                "title": "Tee times are open",
                "body": "Tap to book your next round.",
            },
        ],
    },
    # Smart booking reminders (feature "smart_booking_nudges"): picked per
    # golfer from real data; "pidgin" variants only go out when the
    # "pidgin_notifications" feature is on for them.
    "booking_nudge_usual": {
        "key": "booking_nudge_usual",
        "category": "bookings",
        "name": "Reminder: your usual tee time is open",
        "channels": {"push": True, "in_app": True, "email": False},
        "variants": [
            {
                "tone": "friendly",
                "title": "{{name}}, your {{usual_time}} is still open {{when}} ⛳",
                "body": "{{availability}} Tap to book yours.",
            },
            {
                "tone": "short",
                "title": "{{usual_time}} {{when}} is free, {{name}}",
                "body": "Your usual tee time is open. Book it in one tap before someone else does.",
            },
            {
                "tone": "pidgin",
                "title": "{{name}}, your {{usual_time}} still dey wait you {{when}} o! ⛳",
                "body": "{{availability_pcm}} Book am sharp sharp before e go.",
            },
        ],
    },
    "booking_nudge_suggest": {
        "key": "booking_nudge_suggest",
        "category": "bookings",
        "name": "Reminder: an early tee time is open for you",
        "channels": {"push": True, "in_app": True, "email": False},
        "variants": [
            {
                "tone": "friendly",
                "title": "{{name}}, {{when}}'s {{suggested_time}} is open for you ⛳",
                "body": "Be first on the tee. Tap to book it before someone else does.",
            },
            {
                "tone": "short",
                "title": "{{suggested_time}} {{when}}, {{name}}?",
                "body": "The early tee time is still open. Book it in one tap.",
            },
            {
                "tone": "pidgin",
                "title": "{{name}}, {{suggested_time}} {{when}} dey open for you o ⛳",
                "body": "Be the first person for tee. Book am sharp sharp!",
            },
        ],
    },
    "booking_nudge_scarce": {
        "key": "booking_nudge_scarce",
        "category": "bookings",
        "name": "Reminder: tee times filling up",
        "channels": {"push": True, "in_app": True, "email": False},
        "variants": [
            {
                "tone": "friendly",
                "title": "{{when_title}} morning is filling up 🏌️",
                "body": "Only {{slots_left}} tee times left, {{name}}. Grab yours before they're gone.",
            },
            {
                "tone": "pidgin",
                "title": "{{when_title}} morning don dey full o!",
                "body": "Na only {{slots_left}} tee time remain, {{name}}. Carry your own before e finish.",
            },
        ],
    },
    "booking_nudge_wallet": {
        "key": "booking_nudge_wallet",
        "category": "bookings",
        "name": "Reminder: top up for one-tap booking",
        "channels": {"push": True, "in_app": True, "email": False},
        "variants": [
            {
                "tone": "friendly",
                "title": "Book your next round in one tap 💳",
                "body": "Your wallet has {{balance}}, {{name}}. Top up now and pay for tee times instantly.",
            },
            {
                "tone": "pidgin",
                "title": "Your wallet don low small 💳",
                "body": "{{name}}, top am up make your next booking fast like Tiger swing 🏌️",
            },
        ],
    },
    "booking_reminder": {
        "key": "booking_reminder",
        "category": "bookings",
        "name": "Book-later reminder",
        "channels": {"push": True, "in_app": True, "email": False},
        "variants": [
            {
                "tone": "friendly",
                "title": "Time to book your round",
                "body": "You asked us to remind you{{for_date}}. Tee times are open now.",
            },
            {
                "tone": "short",
                "title": "Reminder: book your tee time",
                "body": "Here's your reminder{{for_date}}. Tap to pick a slot.{{note}}",
            },
            {
                "tone": "playful",
                "title": "Knock knock, {{first_name}} 🏌️",
                "body": "It's your booking reminder{{for_date}}. Your next round is one tap away.",
            },
        ],
    },
    "club_news": {
        "key": "club_news",
        "category": "club_news",
        "name": "Club news",
        "channels": {"push": True, "in_app": True, "email": False},
        "variants": [
            {"tone": "formal", "title": "{{title}}", "body": "{{summary}}"},
        ],
    },
}

FALLBACK_COPY = {"title": "TYB Golf", "body": "You have a new update from the club."}

_PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def fill(text: str, values: Dict[str, Any]) -> str:
    """Replace {{name}} placeholders; unknown names become empty strings."""
    return _PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), "") or ""), text or "").strip()


def pick_variant_index(variant_count: int, seed: str, on: date) -> int:
    """
    Which variant a recipient gets on a day. Stable for (seed, day) so a
    retried send repeats the same copy, offset per recipient so a whole
    club doesn't get identical messages, and advancing by one each day so
    consecutive days always differ.
    """
    if variant_count <= 1:
        return 0
    offset = int(hashlib.sha256((seed or "").encode()).hexdigest(), 16) % variant_count
    return (offset + on.toordinal()) % variant_count


def render(
    template: Optional[Dict[str, Any]],
    values: Dict[str, Any],
    seed: str = "",
    on: Optional[date] = None,
) -> Dict[str, str]:
    """Render a template to {title, body, tone}; falls back to generic copy."""
    variants = [
        v for v in ((template or {}).get("variants") or [])
        if isinstance(v, dict) and (v.get("title") or v.get("body"))
    ]
    if not template or not variants:
        return {**FALLBACK_COPY, "tone": "default"}
    variant = variants[pick_variant_index(len(variants), seed, on or date.today())]
    return {
        "title": fill(variant.get("title") or "", values) or FALLBACK_COPY["title"],
        "body": fill(variant.get("body") or "", values) or FALLBACK_COPY["body"],
        "tone": str(variant.get("tone") or "default"),
    }


def validate_variants(variants: Any) -> List[Dict[str, str]]:
    """Clean admin-submitted variants; raises ValueError when unusable."""
    if not isinstance(variants, list) or not variants:
        raise ValueError("At least one variant is required")
    cleaned = []
    for v in variants:
        if not isinstance(v, dict):
            raise ValueError("Each variant must be an object")
        title = str(v.get("title") or "").strip()
        body = str(v.get("body") or "").strip()
        if not title or not body:
            raise ValueError("Each variant needs a title and a body")
        cleaned.append({"tone": str(v.get("tone") or "friendly").strip()[:30], "title": title[:255], "body": body[:1000]})
    return cleaned
