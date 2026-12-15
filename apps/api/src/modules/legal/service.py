"""Staff-editable legal pages: privacy policy, terms of use and club rules.

Bodies are plain text with "#"/"##" headings and "-" bullets. They are never
HTML: the web pages render them as text nodes, so nothing here needs
sanitising beyond size limits. Until staff save a page, the generic default
body (below) is served so the public pages and app links work from day one.

Public (no auth):
    GET /legal/                -> the three pages (slug, title, url, updated_at)
    GET /legal/{slug}/         -> one page with its body; slug accepts club-rules
Staff/admin:
    GET /legal/manage/         -> the three pages with bodies + is_default
    PUT /legal/manage/{slug}/  {title?, body}
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from decouple import config
from fastapi import HTTPException

from src import Database, logger

SLUGS = ("privacy", "terms", "club_rules")
# Public web paths on the club website (apps/management public pages).
WEB_PATHS = {"privacy": "/privacy", "terms": "/terms", "club_rules": "/club-rules"}
DEFAULT_TITLES = {
    "privacy": "Privacy Policy",
    "terms": "Terms of Use",
    "club_rules": "Club Rules",
}
MAX_BODY_CHARS = 100_000
MAX_TITLE_CHARS = 200

DEFAULT_BODIES = {
    "privacy": """# Introduction
This Privacy Policy explains how the Club ("we", "us", "our") collects, uses and protects your personal information when you use the TYB Golf mobile app, our website and our services. By using them you agree to the practices described here. We process personal data in line with the Nigeria Data Protection Act 2023 and other applicable law.

# Information we collect
- Account details: your name, email address, phone number, username, password (stored securely, never in plain text) and, if you provide them, your date of birth, address and profile photo.
- Membership details: your membership number or TYBID, membership plan and status, and dues history.
- Golf activity: your handicap, rounds, scores, statistics, tee time bookings, tournament entries and achievements.
- Payments: payment and wallet transaction records. Card payments are processed by our payment provider; we do not store your card details.
- Device and usage information: device type, app version, notification tokens and technical logs needed to keep the service working and secure.
- Communications: messages you send us and your notification preferences.

# How we use your information
- To create and manage your account and membership.
- To take bookings, run tournaments, record scores and maintain handicaps.
- To process payments, refunds and wallet top-ups.
- To send service messages and the notifications you choose to receive.
- To keep the service secure, prevent fraud and fix problems.
- To meet our legal, accounting and regulatory obligations.

# Legal basis
We process your information to perform our agreement with you, to meet legal obligations, for our legitimate interests in running the Club safely and efficiently, and, where required, with your consent. You can withdraw consent at any time, for example by turning off notifications in the app.

# Sharing your information
We do not sell your personal information. We share it only:
- With service providers that help us run the service, such as hosting, email, payment and push notification providers, under contracts that protect your data.
- With other members, in a limited way, where a feature requires it, such as your name and scores on a leaderboard or in a shared round.
- Where the law requires it, or to protect the rights, safety and property of the Club, our members or others.

# Where your data is stored
Your data may be processed on servers outside Nigeria. When it is, we take steps to make sure it is protected to the standard required by law.

# How long we keep it
We keep your information for as long as your account is active and as long as needed for the purposes above. Payment, booking and score records may be kept for longer where the law or the Club's accounts require it, but they are no longer linked to your name after your account is deleted.

# Security
We use reasonable technical and organisational measures to protect your information, including encryption in transit and access controls. No system is completely secure, so please keep your sign-in details private and tell us straight away if you think your account has been misused.

# Children
Junior members may use the service with the consent of a parent or guardian. We do not knowingly collect information from children without that consent.

# Your rights
Subject to the law, you can ask to access, correct, delete or receive a copy of your personal information, object to or restrict how we use it, and withdraw consent. To make a request, contact the Club office. You can also complain to the Nigeria Data Protection Commission.

# Deleting your account
You can delete your account at any time in the app (Settings > Delete my account) or by using the delete-account page on our website. Your account is deactivated immediately and your personal details are anonymised after 30 days.

# Changes to this policy
We may update this policy from time to time. We will tell you about significant changes in the app or by email. The date of the latest update is shown on this page.

# Contact us
If you have any questions about this policy or your personal information, please contact the Club office.
""",
    "terms": """# Introduction
These Terms of Use ("Terms") govern your use of the TYB Golf mobile app, our website and related services provided by the Club ("we", "us", "our"). By creating an account or using the service you agree to these Terms, our Privacy Policy and the Club Rules. If you do not agree, please do not use the service.

# Eligibility
You must be at least 18 years old to create an account, or have the consent of a parent or guardian if you are a junior member.

# Your account
- Provide accurate and up-to-date information and keep it current.
- Keep your password and sign-in codes private. You are responsible for activity on your account.
- Tell us straight away if you think someone else has used your account.
- One account per person. Accounts may not be shared or transferred.

# Membership
Membership is subject to the Club's membership terms and the plan you choose. Membership benefits, such as member rates, apply only while your membership is active and paid. Memberships run for the period shown at purchase and do not renew automatically unless stated.

# Bookings
- Tee times and other bookings are subject to availability and are confirmed only once payment is complete.
- Unpaid bookings are held for a limited time and released automatically if payment is not completed.
- Please arrive and check in with the starter before your tee time. Late arrivals may lose their slot.
- Cancellations and refunds follow the cancellation policy shown at the time of booking.

# Payments and wallet
- Prices are shown in Naira before you pay and include any applicable charges.
- Payments are processed securely by our payment provider.
- Wallet balances can be used only for Club services, are not transferable and cannot be exchanged for cash except where required by law.
- Refunds, where due, are made to your wallet or original payment method as stated in the relevant policy.

# Tournaments and scoring
Tournament entry, formats, handicaps and results are governed by the Club's competition rules and the decisions of the competition committee. You agree to record scores honestly and accurately.

# Acceptable use
You agree not to:
- Use the service for any unlawful, fraudulent or harmful purpose.
- Interfere with or try to gain unauthorised access to the service or other accounts.
- Post or share content that is offensive, misleading or infringes the rights of others.
- Harass or abuse other members, guests or staff.

# Content and intellectual property
The app, website and their content belong to the Club or its licensors. You may use them only for your personal, non-commercial use of the service. Content you submit, such as a profile photo, remains yours, but you allow us to use it to provide the service.

# Availability
We aim to keep the service available but do not guarantee that it will be uninterrupted or error-free. We may change, suspend or withdraw features at any time.

# Limitation of liability
To the extent permitted by law, the Club is not liable for indirect or consequential losses arising from your use of the service. Nothing in these Terms limits any liability that cannot be limited by law.

# Suspension and termination
We may suspend or close your account if you breach these Terms or the Club Rules. You may delete your account at any time from the app.

# Changes to these Terms
We may update these Terms from time to time. We will tell you about significant changes in the app. Continuing to use the service after changes take effect means you accept the updated Terms.

# Governing law
These Terms are governed by the laws of the Federal Republic of Nigeria.

# Contact us
If you have any questions about these Terms, please contact the Club office.
""",
    "club_rules": """# General
- These rules apply to all members, guests and visitors on the course and in the Club's facilities.
- Members are responsible for knowing and following these rules and any notices issued by the Club.
- The Club's management may update these rules from time to time.

# Tee times and check-in
- Book your tee time in advance through the app or with the Club office.
- Check in with the starter at least 10 minutes before your tee time.
- Players who are late may lose their tee time.
- The maximum group size is four players unless the starter agrees otherwise.

# Pace of play
- Keep up with the group in front of you, not just ahead of the group behind.
- Be ready to play when it is your turn.
- If your group falls behind, let faster groups play through.

# Care of the course
- Repair divots and pitch marks and rake bunkers after use.
- Keep carts and trolleys on paths and away from greens and tees.
- Follow any temporary course notices and ground-under-repair markings.

# Etiquette
- Be courteous to other players, guests and staff at all times.
- Keep noise to a minimum and keep mobile phones on silent on the course.
- Wait until the group ahead is out of range before playing your shot.

# Dress code
- Appropriate golf attire is required on the course and in the clubhouse.
- Collared shirts and tailored trousers or shorts are expected. Golf shoes with soft spikes only.

# Guests
- Members may bring guests, subject to availability and guest fees.
- Members are responsible for the conduct of their guests and for any fees they owe.

# Safety
- Shout "Fore" to warn others of a ball heading towards them.
- Stop play and leave the course immediately when lightning or a storm warning is announced.
- Report any accident or injury to the Club office straight away.

# Handicaps and competitions
- Handicaps are managed under the World Handicap System. Changes to your handicap index are approved by the Club.
- Competitions are run under the Rules of Golf and any local rules issued by the competition committee, whose decisions are final.
- Record scores honestly. Cheating or falsifying scores may lead to disqualification and disciplinary action.

# Clubhouse and facilities
- Respect Club property and other members' use of the facilities.
- Follow any posted rules for the clubhouse, practice areas and other facilities.

# Discipline
Breaches of these rules may result in a warning, suspension or termination of membership, at the discretion of the Club's management.
""",
}


def normalize_slug(raw: Any) -> Optional[str]:
    slug = str(raw or "").strip().lower().replace("-", "_")
    if slug in ("privacy_policy",):
        slug = "privacy"
    if slug in ("terms_and_conditions", "terms_of_use"):
        slug = "terms"
    return slug if slug in SLUGS else None


def _err(status: int, code: str, message: str, field: Optional[str] = None) -> HTTPException:
    detail: Dict[str, Any] = {"message": message, "code": code}
    if field:
        detail["field"] = field
    return HTTPException(status_code=status, detail=detail)


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return str(value)


async def public_web_base_url() -> str:
    """The club website (the management app's public pages). Same rule as
    other public web links (achievement shares): APP_BASE_URL, else the
    website link in system settings."""
    base = (config("APP_BASE_URL", default="") or "").strip()
    if not base:
        try:
            from src.services.settings_service import settings_service

            base = (await settings_service.get_website_link()) or ""
        except Exception:
            base = ""
    return base.strip().rstrip("/")


async def legal_urls() -> Dict[str, str]:
    """Absolute URLs of the public legal pages (and the deletion request
    page), for the app's public config. Empty strings if no web host is
    configured."""
    base = await public_web_base_url()
    if not base:
        return {"privacy": "", "terms": "", "club_rules": "", "delete_account": ""}
    urls = {slug: f"{base}{path}" for slug, path in WEB_PATHS.items()}
    urls["delete_account"] = f"{base}/delete-account"
    return urls


class LegalRepository:
    def __init__(self, db: Database):
        self.db = db

    async def list_documents(self) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            "SELECT slug, title, body, updated_by, updated_at FROM legal_documents"
        )
        return [dict(r) for r in rows or []]

    async def get_document(self, slug: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            "SELECT slug, title, body, updated_by, updated_at FROM legal_documents WHERE slug = $1",
            (slug,),
        )
        return dict(rows[0]) if rows else None

    async def upsert_document(
        self, slug: str, title: str, body: str, updated_by: Optional[str]
    ) -> Dict[str, Any]:
        rows = await self.db.select(
            """
            INSERT INTO legal_documents (slug, title, body, updated_by, updated_at)
            VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
            ON CONFLICT (slug) DO UPDATE
               SET title = EXCLUDED.title, body = EXCLUDED.body,
                   updated_by = EXCLUDED.updated_by, updated_at = CURRENT_TIMESTAMP
            RETURNING slug, title, body, updated_by, updated_at
            """,
            (slug, title, body, updated_by),
        )
        return dict(rows[0])


class LegalService:
    def __init__(self, db: Database, repository: Optional[LegalRepository] = None):
        self.repository = repository or LegalRepository(db)

    @staticmethod
    def _shape(slug: str, row: Optional[Dict[str, Any]], base: str, with_body: bool) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "slug": slug,
            "title": (row or {}).get("title") or DEFAULT_TITLES[slug],
            "url": f"{base}{WEB_PATHS[slug]}" if base else "",
            "path": WEB_PATHS[slug],
            "updated_at": _iso((row or {}).get("updated_at")),
            "is_default": row is None,
        }
        if with_body:
            out["body"] = (row or {}).get("body") or DEFAULT_BODIES[slug]
        return out

    async def _rows(self) -> Dict[str, Dict[str, Any]]:
        try:
            return {r["slug"]: r for r in await self.repository.list_documents()}
        except Exception as exc:  # table missing before migration: serve defaults
            logger.error(f"legal documents lookup failed: {exc}")
            return {}

    async def list_documents(self, with_body: bool = False) -> List[Dict[str, Any]]:
        rows = await self._rows()
        base = await public_web_base_url()
        return [self._shape(slug, rows.get(slug), base, with_body) for slug in SLUGS]

    async def get_document(self, raw_slug: Any) -> Dict[str, Any]:
        slug = normalize_slug(raw_slug)
        if not slug:
            raise _err(404, "NOT_FOUND", "That page doesn't exist.")
        try:
            row = await self.repository.get_document(slug)
        except Exception as exc:
            logger.error(f"legal document lookup failed: {exc}")
            row = None
        return self._shape(slug, row, await public_web_base_url(), True)

    async def update_document(
        self, raw_slug: Any, payload: Dict[str, Any], staff_id: Optional[str]
    ) -> Dict[str, Any]:
        slug = normalize_slug(raw_slug)
        if not slug:
            raise _err(404, "NOT_FOUND", "That page doesn't exist.")
        body = payload.get("body")
        if not isinstance(body, str) or not body.strip():
            raise _err(400, "BODY_REQUIRED", "The page can't be empty.", "body")
        body = body.replace("\r\n", "\n").strip()
        if len(body) > MAX_BODY_CHARS:
            raise _err(
                400, "BODY_TOO_LONG",
                f"The page is too long (max {MAX_BODY_CHARS:,} characters).", "body",
            )
        title = payload.get("title")
        title = str(title).strip() if isinstance(title, str) and title.strip() else DEFAULT_TITLES[slug]
        if len(title) > MAX_TITLE_CHARS:
            raise _err(400, "TITLE_TOO_LONG", "The title is too long.", "title")
        row = await self.repository.upsert_document(slug, title, body, staff_id)
        return self._shape(slug, row, await public_web_base_url(), True)
