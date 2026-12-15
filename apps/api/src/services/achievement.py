import secrets
from typing import Any, Dict, List, Optional

import qrcode
from decouple import config
from oguild.log import Logger

from src import database
from src.services.notification import notification_service
from src.services.settings_service import settings_service

logger = Logger("achievement_service").get_logger()

# Crockford-style base32: no I/L/O/U, so codes read back unambiguously.
SHARE_CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
SHARE_CODE_LENGTH = 10  # 50 bits — unguessable for a public-by-code link


def generate_share_code() -> str:
    return "".join(secrets.choice(SHARE_CODE_ALPHABET) for _ in range(SHARE_CODE_LENGTH))


def qr_matrix(data: str) -> List[str]:
    """QR code for `data` as rows of '1' (dark) / '0' (light), no quiet
    zone — the app draws it as vector squares in its own colours, so no
    QR library (or image) is needed on the device."""
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0)
    qr.add_data(data)
    qr.make(fit=True)
    return ["".join("1" if cell else "0" for cell in row) for row in qr.get_matrix()]


class AchievementService:
    """
    Evaluates and awards achievements when a round completes.

    Deliberately reads `account_statistics` rather than re-deriving lifetime
    totals (rounds played, eagles, best score) from raw scores — a DB
    trigger (`update_user_stats_trigger` in schema/04-triggers.sql) already
    recalculates that table the instant `rounds.is_complete` flips to true,
    which happens just before this runs in `RoundService.complete_round`. So
    by the time this executes, those totals already reflect the round that
    just finished. Only per-round specifics (hole-in-one, birdie streak,
    under-par) need a fresh query against this one round's own scores.
    """

    def __init__(self):
        self.db = database

    async def evaluate_and_award(
        self, account_id: str, round_id: str, hole_count: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        stats_rows = await self.db.select(
            "SELECT total_rounds, total_eagles FROM account_statistics WHERE account_id = $1",
            (account_id,),
        )
        stats = dict(stats_rows[0]) if stats_rows else {}
        total_rounds = stats.get("total_rounds") or 0
        total_eagles = stats.get("total_eagles") or 0

        if hole_count is None:
            round_rows = await self.db.select(
                "SELECT hole_count FROM rounds WHERE id = $1",
                (round_id,),
            )
            hole_count = (dict(round_rows[0]).get("hole_count") if round_rows else None) or 18
        hole_count = int(hole_count)

        hole_rows = await self.db.select(
            """
            SELECT rs.hole_number, rs.strokes, h.par
            FROM round_scores rs
            JOIN rounds r ON rs.round_id = r.id
            JOIN holes h ON rs.hole_number = h.hole_number AND h.id IN (
                SELECT hole_id FROM scorecard_holes WHERE scorecard_id = r.scorecard_id
            )
            WHERE rs.round_id = $1 AND rs.account_id = $2
            ORDER BY rs.hole_number
            """,
            (round_id, account_id),
        )
        holes = [dict(r) for r in hole_rows or []]
        total_strokes = sum(h["strokes"] for h in holes)
        total_par = sum(h["par"] for h in holes if h["par"] is not None)
        # Round-level awards (under par, personal best) only count a round
        # played in full -- 12 under on 4 holes isn't a round.
        played_full_round = (
            len({h["hole_number"] for h in holes}) >= hole_count
            and all(h["par"] is not None for h in holes)
        )

        keys_to_award = set()
        if total_rounds == 1:
            keys_to_award.add("first_round")
        if total_rounds >= 10:
            keys_to_award.add("rounds_10")
        if total_rounds >= 50:
            keys_to_award.add("rounds_50")
        if any(h["strokes"] == 1 for h in holes):
            keys_to_award.add("hole_in_one")
        if total_eagles >= 1:
            keys_to_award.add("eagle_eye")
        if self._longest_birdie_streak(holes) >= 3:
            keys_to_award.add("birdie_streak")
        if played_full_round and total_par > 0 and total_strokes < total_par:
            keys_to_award.add("under_par")
        # First round already has no prior best to beat — "first_round"
        # covers that milestone, this one is specifically about *improving*
        # on the lowest earlier full-round total of the same length.
        # (account_statistics.best_score is the best single *hole*, so it
        # can't be used here.)
        if played_full_round:
            previous_best = await self._previous_best_round_total(
                account_id, round_id, hole_count
            )
            if previous_best is not None and total_strokes < previous_best:
                keys_to_award.add("personal_best")

        if not keys_to_award:
            return []

        definitions = await self.db.select(
            "SELECT id, key, name, description, icon_name FROM achievements"
        )
        awarded: List[Dict[str, Any]] = []
        for row in definitions or []:
            achievement = dict(row)
            if achievement["key"] not in keys_to_award:
                continue
            inserted = await self.db.select(
                """
                INSERT INTO account_achievements (account_id, achievement_id, round_id, share_code)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (account_id, achievement_id) DO NOTHING
                RETURNING id
                """,
                (account_id, achievement["id"], round_id, generate_share_code()),
            )
            if not inserted:
                continue  # already earned previously
            awarded.append(achievement)
            try:
                await notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="achievement_earned",
                    title=f"Achievement unlocked: {achievement['name']}",
                    message=achievement.get("description") or achievement["name"],
                    data={"achievement_key": achievement["key"], "round_id": str(round_id)},
                    send_push=True,
                )
            except Exception as e:
                logger.error(f"Failed to notify achievement {achievement['key']} for {account_id}: {e}")

        return awarded

    async def get_account_achievements(self, account_id: str) -> Dict[str, Any]:
        """Every achievement definition, each flagged with whether (and when)
        this account has earned it — enough for a locked/earned badge shelf
        without a second round-trip."""
        rows = await self.db.select(
            """
            SELECT a.id, a.key, a.name, a.description, a.icon_name, a.category,
                   aa.id AS account_achievement_id, aa.earned_at, aa.share_code
            FROM achievements a
            LEFT JOIN account_achievements aa
              ON aa.achievement_id = a.id AND aa.account_id = $1
            ORDER BY (aa.earned_at IS NULL), aa.earned_at DESC, a.name
            """,
            (account_id,),
        )
        achievements = [dict(r) for r in rows or []]
        base_url = await self._public_base_url()
        for a in achievements:
            a["earned"] = a.get("earned_at") is not None
            row_id = a.pop("account_achievement_id", None)
            if not a["earned"]:
                a["share_code"] = None
                a["share_url"] = None
                a["share_qr"] = None
                continue
            if not a.get("share_code") and row_id:
                # Rows earned before share codes existed (or missed by the
                # backfill) get one the first time they're listed.
                a["share_code"] = await self._assign_share_code(str(row_id))
            a["share_url"] = (
                f"{base_url}/a/{a['share_code']}" if a.get("share_code") else None
            )
            a["share_qr"] = qr_matrix(a["share_url"]) if a["share_url"] else None
        return {
            "achievements": achievements,
            "earned_count": sum(1 for a in achievements if a["earned"]),
            "total_count": len(achievements),
        }

    async def get_public_achievement(self, code: str) -> Optional[Dict[str, Any]]:
        """The public, verifiable view of one earned achievement, looked up by
        its share code. Shares only first name + last initial."""
        code = (code or "").strip().upper()
        if not code or len(code) > 16:
            return None
        rows = await self.db.select(
            """
            SELECT a.key, a.name, a.description, a.icon_name, a.category,
                   aa.earned_at, aa.share_code,
                   acc.first_name, acc.last_name
            FROM account_achievements aa
            JOIN achievements a ON a.id = aa.achievement_id
            JOIN accounts acc ON acc.id = aa.account_id
            WHERE aa.share_code = $1
            LIMIT 1
            """,
            (code,),
        )
        if not rows:
            return None
        row = dict(rows[0])
        first = (row.pop("first_name") or "").strip()
        last = (row.pop("last_name") or "").strip()
        row["player_name"] = (f"{first} {last[:1]}." if last else first) or "A TYB golfer"
        row["club_name"] = await self._club_name()
        row["share_url"] = f"{await self._public_base_url()}/a/{row['share_code']}"
        return row

    async def _assign_share_code(self, account_achievement_id: str) -> Optional[str]:
        for _ in range(3):
            code = generate_share_code()
            try:
                updated = await self.db.select(
                    """
                    UPDATE account_achievements SET share_code = $2
                    WHERE id = $1 AND share_code IS NULL
                    RETURNING share_code
                    """,
                    (account_achievement_id, code),
                )
                return dict(updated[0])["share_code"] if updated else None
            except Exception as e:  # unique collision — vanishingly rare, retry
                logger.warning(f"Share code collision for {account_achievement_id}: {e}")
        return None

    @staticmethod
    async def _public_base_url() -> str:
        base = (config("APP_BASE_URL", default="") or "").strip()
        if not base:
            try:
                base = await settings_service.get_website_link()
            except Exception:
                base = "https://api.tybigrcc.ng"
        return base.rstrip("/")

    @staticmethod
    async def _club_name() -> str:
        try:
            return await settings_service.get_app_name()
        except Exception:
            return "TYB Golf"

    async def _previous_best_round_total(
        self, account_id: str, round_id: str, hole_count: int
    ) -> Optional[int]:
        """Lowest total strokes over this account's other completed rounds
        of the same length that were played in full; None if there are
        none."""
        rows = await self.db.select(
            """
            SELECT MIN(t.total_strokes) AS best_total
            FROM (
                SELECT r.id, SUM(rs.strokes) AS total_strokes
                FROM rounds r
                JOIN round_scores rs ON rs.round_id = r.id
                WHERE rs.account_id = $1
                  AND r.id <> $2
                  AND r.is_complete = true
                  AND COALESCE(r.hole_count, 18) = $3
                GROUP BY r.id
                HAVING COUNT(DISTINCT rs.hole_number) >= $3
            ) t
            """,
            (account_id, round_id, int(hole_count)),
        )
        if not rows:
            return None
        best = dict(rows[0]).get("best_total")
        return int(best) if best is not None else None

    @staticmethod
    def _longest_birdie_streak(holes: List[Dict[str, Any]]) -> int:
        best = 0
        current = 0
        for h in holes:
            if h.get("par") is not None and h["strokes"] == h["par"] - 1:
                current += 1
                best = max(best, current)
            else:
                current = 0
        return best


achievement_service = AchievementService()
