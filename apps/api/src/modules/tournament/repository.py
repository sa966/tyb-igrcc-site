import json
from decimal import Decimal
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src import Database
from src.core.manager import BaseManager
from src.modules.membership.active import CLUB_TIMEZONE
from oguild.logs import logger


class TournamentRepository(BaseManager):
    """
    Handles database operations for Tournaments, Registrations, Rounds, and Leaderboards.
    """

    def __init__(self, db: Database):
        super().__init__(db)

    @staticmethod
    def _normalize_json_fields(row: Dict[str, Any]) -> Dict[str, Any]:
        json_fields = {
            "prizes",
            "divisions",
            "flights",
            "sponsorships",
            "payout_rules",
            "registration_metadata",
        }
        normalized = dict(row)
        for key in json_fields:
            value = normalized.get(key)
            if isinstance(value, str):
                try:
                    normalized[key] = json.loads(value)
                except Exception:
                    pass
        return normalized

    async def account_has_active_membership(
        self, account_id: str, on_date: Any = None
    ) -> bool:
        """
        Whether an account holds a currently active membership.

        This is the single definition of "is a member" used to decide whether a
        tournament's participation_type lets the account in. Kept as one query so
        the join list and the join enforcement cannot drift apart.
        """
        try:
            from src.modules.membership.active import is_active_member

            # Shared rule: active and in date today at the club (an old
            # 'active' row from a lapsed year no longer counts).
            # `on_date` (e.g. the tournament start date) when the question
            # is about an event rather than today.
            return await is_active_member(self.db, account_id, on_date)
        except Exception:
            # Fail closed would hide every member-only tournament from members if
            # the query is wrong, so surface it instead of guessing.
            logger.error(
                f"[TOURNAMENT] membership lookup failed for {account_id}",
                exc_info=True,
            )
            raise

    async def get_joinable_tournaments(
        self,
        account_id: str,
        is_member: bool,
    ) -> List[Dict[str, Any]]:
        """
        Tournaments with registration open that this account is allowed to enter.

        Eligibility is pushed into SQL so the list cannot offer a join the
        register endpoint would then reject. already_registered is returned
        rather than filtered out so the caller can hide the button for a
        tournament the account is already in.
        """
        eligible_case = "t.participation_type = 'all'"
        params: List[Any] = [account_id]
        if is_member:
            # A member satisfies 'all' and 'members_only'.
            eligible_case = "t.participation_type IN ('all', 'members_only')"
        else:
            eligible_case = "t.participation_type IN ('all', 'non_members_only')"

        query = f"""
            SELECT
                t.id,
                t.name,
                t.description,
                t.venue_name,
                t.course_name,
                t.status,
                t.start_date,
                t.end_date,
                t.registration_start_date,
                t.registration_end_date,
                t.entry_fee,
                t.entry_fee_member,
                t.entry_fee_non_member,
                t.currency,
                t.max_participants,
                t.min_participants,
                t.participation_type,
                t.registration_requires_approval,
                t.number_of_rounds,
                COALESCE(counts.registered_count, 0) AS registered_count,
                EXISTS (
                    SELECT 1
                    FROM tournament_registrations tr
                    WHERE tr.tournament_id = t.id
                      AND tr.account_id = $1
                      AND tr.status IN ('pending', 'confirmed')
                ) AS already_registered
            FROM tournaments t
            LEFT JOIN LATERAL (
                SELECT COUNT(*) AS registered_count
                FROM tournament_registrations cr
                WHERE cr.tournament_id = t.id
                  AND cr.status IN ('pending', 'confirmed')
            ) counts ON TRUE
            WHERE t.is_active = true
              AND t.status = 'open_registration'
              AND ({eligible_case})
              AND (t.registration_start_date IS NULL OR t.registration_start_date <= NOW())
              AND (t.registration_end_date IS NULL OR t.registration_end_date >= NOW())
            ORDER BY t.start_date ASC, t.name ASC
        """
        result = await self.db.select(query, tuple(params))
        rows = result or []
        return [dict(row) for row in rows]

    async def get_tournament_with_counts(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        """
        Fetch tournaments matching filters, enriched with registration and round counts.
        """
        result = await self.get_data("tournaments", filters=filters)
        tournaments = result.get("data", [])

        # Enrichment logic (moved from manager's get_tournaments loop)
        # Note: This could be optimized with JOINs in a custom query, but keeping logic consistent for now.
        for idx, tournament in enumerate(tournaments):
            tournament = self._normalize_json_fields(tournament)
            tournament_id = tournament["id"]

            count_query = """
                SELECT COUNT(*) as total
                FROM tournament_registrations
                WHERE tournament_id = $1 AND status IN ('confirmed', 'pending')
            """
            count_result = await self.db.select(count_query, (tournament_id,))
            tournament["registered_count"] = count_result[0]["total"] if count_result else 0
            approved_query = """
                SELECT COUNT(*) as total
                FROM tournament_registrations
                WHERE tournament_id = $1 AND status = 'confirmed'
            """
            approved_result = await self.db.select(approved_query, (tournament_id,))
            tournament["approved_count"] = approved_result[0]["total"] if approved_result else 0

            rounds_query = """
                SELECT COUNT(*) as total, MAX(round_number) as max_round
                FROM tournament_rounds
                WHERE tournament_id = $1
            """
            rounds_result = await self.db.select(rounds_query, (tournament_id,))
            tournament["rounds_count"] = rounds_result[0]["total"] if rounds_result else 0
            tournament["max_round_number"] = rounds_result[0]["max_round"] if rounds_result else None
            tournaments[idx] = tournament
        result["data"] = [self._normalize_json_fields(t) for t in tournaments]

        return result

    async def get_tournament_details(self, tournament_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch a single tournament with full details (rounds, teams, registration counts).
        """
        tournament_res = await self.get_data("tournaments", filters={"id": tournament_id})
        # Extract single item from list or dict structure
        tournament = None
        if isinstance(tournament_res, dict) and "data" in tournament_res:
            if tournament_res["data"]:
                tournament = tournament_res["data"][0]
        elif isinstance(tournament_res, list) and tournament_res:
             tournament = tournament_res[0]
        elif isinstance(tournament_res, dict) and tournament_res.get("id"):
             tournament = tournament_res
        
        if not tournament:
            return None
        tournament = self._normalize_json_fields(tournament)

        # Registered Count
        count_query = """
            SELECT COUNT(*) as total
            FROM tournament_registrations
            WHERE tournament_id = $1 AND status IN ('confirmed', 'pending')
        """
        count_result = await self.db.select(count_query, (tournament_id,))
        tournament["registered_count"] = count_result[0]["total"] if count_result else 0

        # Rounds
        rounds_query = """
            SELECT 
                tr.id, tr.round_id, tr.round_number, tr.is_final_round,
                r.name as round_name, r.start_date as round_date, 
                r.start_time as start_time, r.is_complete
            FROM tournament_rounds tr
            LEFT JOIN rounds r ON tr.round_id = r.id
            WHERE tr.tournament_id = $1
            ORDER BY tr.round_number ASC
        """
        rounds_result = await self.db.select(rounds_query, (tournament_id,))
        tournament["rounds"] = rounds_result or []

        # Teams
        teams = await self.get_tournament_teams(tournament_id)
        tournament["teams"] = teams or []

        return tournament

    async def get_tournament_registrations_detailed(self, tournament_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                tr.id,
                tr.tournament_id,
                tr.account_id,
                tr.registration_number,
                tr.status,
                tr.registration_role,
                tr.source,
                tr.registered_by_admin,
                tr.handicap_at_registration,
                tr.playing_handicap,
                tr.payment_id,
                tr.payment_status,
                tr.registration_metadata,
                tr.registered_at,
                tr.confirmed_at,
                tr.approved_by,
                approver.first_name as approved_by_first_name,
                approver.last_name as approved_by_last_name,
                tr.approval_note,
                tr.cancelled_at,
                tr.cancellation_reason,
                tr.created_at,
                tr.updated_at,
                a.first_name,
                a.last_name,
                a.gender,
                a.phone_number,
                a.username,
                a.profile_image_url,
                g.handicap,
                team.team_id,
                team.team_name,
                CASE WHEN team.team_id IS NULL THEN false ELSE true END AS in_team
            FROM tournament_registrations tr
            INNER JOIN accounts a ON tr.account_id = a.id
            LEFT JOIN golfers g ON g.account_id = a.id
            LEFT JOIN accounts approver ON tr.approved_by = approver.id
            LEFT JOIN LATERAL (
                SELECT
                    tt.id AS team_id,
                    tt.team_name
                FROM tournament_team_members ttm
                INNER JOIN tournament_teams tt ON tt.id = ttm.team_id
                WHERE ttm.account_id = tr.account_id
                  AND tt.tournament_id = tr.tournament_id
                ORDER BY ttm.joined_at DESC
                LIMIT 1
            ) team ON TRUE
            WHERE tr.tournament_id = $1
            ORDER BY tr.created_at ASC
        """
        result = await self.db.select(query, (tournament_id,))
        return [self._normalize_json_fields(r) for r in (result or [])]

    async def get_tournament_registration_by_id(
        self, registration_id: str
    ) -> Optional[Dict[str, Any]]:
        result = await self.get_data(
            "tournament_registrations", filters={"id": registration_id}
        )
        if isinstance(result, dict) and result.get("data"):
            return result["data"][0]
        if isinstance(result, dict) and result.get("id"):
            return result
        return None

    async def clear_tournament_fields(
        self, tournament_id: str, fields: List[str]
    ) -> None:
        """
        Set the given (caller-whitelisted) columns to NULL. The generic
        update_data silently drops None values, so clearing an optional
        field needs its own statement.
        """
        if not fields:
            return
        for field in fields:
            self._assert_safe_identifier(field, "field name")
        assignments = ", ".join(f"{field} = NULL" for field in fields)
        await self.db.commit(
            f"UPDATE tournaments SET {assignments}, updated_at = NOW() WHERE id = $1",
            (str(tournament_id),),
        )

    async def lock_tournament_for_registration(
        self, tournament_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Row-lock the tournament (must be called inside a transaction) so
        capacity checks and the registration write that follows them are
        serialized per tournament.
        """
        rows = await self.db.select(
            """
            SELECT id, max_participants
            FROM tournaments
            WHERE id = $1
            FOR UPDATE
            """,
            (tournament_id,),
        )
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            return dict(rows[0])
        return None

    async def get_registration_count(self, tournament_id: str) -> int:
        count_query = """
            SELECT COUNT(*) as total
            FROM tournament_registrations
            WHERE tournament_id = $1 AND status IN ('confirmed', 'pending')
        """
        count_result = await self.db.select(count_query, (tournament_id,))
        return count_result[0]["total"] if count_result else 0

    async def get_tournament_handicap_allowance(self, tournament_id: str) -> Any:
        rows = await self.db.select(
            "SELECT handicap_allowance FROM tournaments WHERE id = $1",
            (str(tournament_id),),
        )
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            return rows[0].get("handicap_allowance")
        return None

    async def refreeze_playing_handicaps(
        self, tournament_id: str, allowance_percent: float
    ) -> None:
        """Re-apply a changed handicap allowance to every frozen index
        (SQL ROUND on numeric rounds halves away from zero, like
        round_half_away_from_zero)."""
        await self.db.commit(
            """
            UPDATE tournament_registrations
            SET playing_handicap = ROUND(handicap_at_registration * $2::numeric / 100)::integer,
                updated_at = CURRENT_TIMESTAMP
            WHERE tournament_id = $1
              AND handicap_at_registration IS NOT NULL
              AND COALESCE(registration_metadata->>'playing_handicap_manual', 'false') <> 'true'
            """,
            (str(tournament_id), Decimal(str(allowance_percent))),
        )

    async def set_registration_playing_handicap(
        self, registration_id: str, playing_handicap: Optional[int], manual: bool
    ) -> Optional[Dict[str, Any]]:
        """Stores an organiser-set playing handicap (flagged so a later allowance
        change does not overwrite it), or the recomputed one when `manual` is off."""
        rows = await self.db.select(
            """
            UPDATE tournament_registrations
            SET playing_handicap = $2,
                registration_metadata = jsonb_set(
                    COALESCE(registration_metadata, '{}'::jsonb),
                    '{playing_handicap_manual}', to_jsonb($3::boolean)
                ),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            RETURNING id, tournament_id, account_id, handicap_at_registration, playing_handicap
            """,
            (registration_id, playing_handicap, manual),
        )
        return rows[0] if rows else None

    async def account_has_tournament_scores(self, tournament_id: str, account_id: str) -> bool:
        rows = await self.db.select(
            """
            SELECT 1
            FROM round_scores rs
            JOIN tournament_rounds tr ON tr.round_id = rs.round_id
            WHERE tr.tournament_id = $1 AND rs.account_id = $2
            LIMIT 1
            """,
            (tournament_id, account_id),
        )
        return bool(rows)

    async def delete_registration_cascade(
        self, tournament_id: str, account_id: str, registration_id: str
    ) -> None:
        """Takes a person out of the tournament entirely: team seats, round
        lists and the registration itself (its roles and scoring permissions
        go with it)."""
        async with self.db.transaction():
            await self.db.commit(
                """
                DELETE FROM tournament_team_members
                WHERE account_id = $2
                  AND team_id IN (SELECT id FROM tournament_teams WHERE tournament_id = $1)
                """,
                (tournament_id, account_id),
            )
            await self.db.commit(
                """
                DELETE FROM round_participants
                WHERE account_id = $2
                  AND round_id IN (SELECT round_id FROM tournament_rounds WHERE tournament_id = $1)
                """,
                (tournament_id, account_id),
            )
            await self.db.commit(
                "DELETE FROM tournament_registrations WHERE id = $1",
                (registration_id,),
            )

    async def delete_scorer_permissions_for_registration(self, registration_id: str) -> None:
        await self.db.commit(
            "DELETE FROM tournament_scorer_permissions WHERE registration_id = $1",
            (registration_id,),
        )

    async def get_unplaced_paid_waitlist(self, now: Any) -> List[Dict[str, Any]]:
        """Paid waitlisted entries for tournaments whose registration has
        closed (registration_end_date, or the start date at club midnight
        when no close was set) -- they never got a place."""
        rows = await self.db.select(
            """
            SELECT
                tr.id AS registration_id,
                tr.tournament_id,
                tr.account_id,
                tr.payment_id,
                tr.registration_number,
                t.name AS tournament_name,
                t.currency
            FROM tournament_registrations tr
            JOIN tournaments t ON t.id = tr.tournament_id
            WHERE tr.status = 'waitlisted'
              AND tr.payment_status = 'paid'
              AND tr.payment_id IS NOT NULL
              AND COALESCE(
                    t.registration_end_date,
                    (t.start_date::timestamp AT TIME ZONE $2)
                  ) <= $1
            ORDER BY tr.tournament_id, tr.registered_at
            """,
            (now, CLUB_TIMEZONE),
        )
        return [dict(r) for r in rows] if isinstance(rows, list) else []

    async def lock_waitlisted_paid_registration(
        self, registration_id: str
    ) -> Optional[Dict[str, Any]]:
        """Row-lock a registration that is still a paid waitlist entry (must be
        called inside a transaction). None when it has meanwhile been
        confirmed, cancelled or refunded -- the refund must then not happen."""
        rows = await self.db.select(
            """
            SELECT id, status, payment_status, payment_id
            FROM tournament_registrations
            WHERE id = $1
              AND status = 'waitlisted'
              AND payment_status = 'paid'
            FOR UPDATE
            """,
            (str(registration_id),),
        )
        return dict(rows[0]) if isinstance(rows, list) and rows else None

    async def lock_registration(self, registration_id: str) -> Optional[Dict[str, Any]]:
        """Row-lock a registration and return its current state (inside a
        transaction)."""
        rows = await self.db.select(
            """
            SELECT id, status, payment_status, payment_id
            FROM tournament_registrations
            WHERE id = $1
            FOR UPDATE
            """,
            (str(registration_id),),
        )
        return dict(rows[0]) if isinstance(rows, list) and rows else None

    async def mark_waitlist_refunded(self, registration_id: str, reason: str) -> None:
        await self.db.commit(
            """
            UPDATE tournament_registrations
            SET status = 'cancelled',
                payment_status = 'refunded',
                cancelled_at = CURRENT_TIMESTAMP,
                cancellation_reason = $2,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND status = 'waitlisted'
            """,
            (str(registration_id), reason),
        )

    async def get_existing_registration(self, tournament_id: str, account_id: str) -> Optional[Dict[str, Any]]:
        res = await self.get_data(
            "tournament_registrations",
            filters={"tournament_id": tournament_id, "account_id": account_id},
        )
        if isinstance(res, dict) and "data" in res and res["data"]:
             return res["data"][0]
        return None

    async def get_registrants_account_ids(self, tournament_id: str) -> List[str]:
        # Players only (marshals/officials are scorers, not competitors) and as
        # plain strings — the round participant resolver rejects UUID objects.
        query = """
            SELECT account_id FROM tournament_registrations
            WHERE tournament_id = $1 AND status = 'confirmed'
              AND COALESCE(registration_role, 'player') = 'player'
        """
        result = await self.db.select(query, (tournament_id,))
        return [str(r["account_id"]) for r in (result or [])]

    async def get_live_score_audience_account_ids(self, tournament_id: str) -> List[str]:
        """Everyone who should hear a tournament's live standings: every active golfer
        (members, not guests), plus anyone confirmed in this tournament whatever their
        account type (marshals, officials)."""
        rows = await self.db.select(
            """
            SELECT id AS account_id FROM accounts
            WHERE account_type = 'golfer'
              AND COALESCE(is_active, true) = true
              AND COALESCE(is_guest, false) = false
              AND anonymized_at IS NULL
            UNION
            SELECT account_id FROM tournament_registrations
            WHERE tournament_id = $1 AND status = 'confirmed'
            """,
            (tournament_id,),
        )
        return [str(r["account_id"]) for r in (rows or [])]

    async def get_account_by_tybid(self, tybid: str) -> Optional[Dict[str, Any]]:
        from src.modules.authentication.identity import tybid_from_membership_no

        result = await self.get_data("accounts", filters={"tybid": tybid_from_membership_no(tybid)})
        if isinstance(result, dict) and result.get("data"):
            return result["data"][0]
        return None

    async def get_guest_account_by_name(
        self, first_name: str, last_name: str
    ) -> Optional[Dict[str, Any]]:
        first = str(first_name).strip()
        last = str(last_name).strip()
        if last:
            rows = await self.db.select(
                """
                SELECT *
                FROM accounts
                WHERE LOWER(first_name) = LOWER($1)
                  AND LOWER(last_name) = LOWER($2)
                  AND account_type = 'guest'
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (first, last),
            )
        else:
            # Name-only imports should match previous defaulted "Guest" last-name rows too.
            rows = await self.db.select(
                """
                SELECT *
                FROM accounts
                WHERE LOWER(first_name) = LOWER($1)
                  AND account_type = 'guest'
                  AND (
                    COALESCE(TRIM(last_name), '') = ''
                    OR LOWER(TRIM(last_name)) = 'guest'
                  )
                ORDER BY
                  CASE
                    WHEN COALESCE(TRIM(last_name), '') = '' THEN 0
                    ELSE 1
                  END,
                  created_at ASC
                LIMIT 1
                """,
                (first,),
            )
        if rows:
            return rows[0]
        return None

    async def get_confirmed_registration_for_account(
        self, tournament_id: str, account_id: str
    ) -> Optional[Dict[str, Any]]:
        result = await self.get_data(
            "tournament_registrations",
            filters={
                "tournament_id": tournament_id,
                "account_id": account_id,
                "status": "confirmed",
            },
        )
        if isinstance(result, dict) and result.get("data"):
            return result["data"][0]
        return None

    async def get_my_tournament_registrations(
        self, account_id: str
    ) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT
                tr.id AS registration_id,
                tr.tournament_id,
                tr.registration_role,
                tr.status AS registration_status,
                t.name AS tournament_name,
                t.status AS tournament_status,
                t.start_date,
                t.end_date,
                t.venue_name,
                t.course_name,
                t.course_id,
                t.holes_per_round,
                t.number_of_rounds,
                COALESCE(
                    array_agg(trr.role) FILTER (WHERE trr.role IS NOT NULL),
                    ARRAY[]::varchar[]
                ) AS additional_roles,
                COALESCE(
                    (
                        SELECT json_agg(
                            json_build_object(
                                'id', tr2.id,
                                'round_id', tr2.round_id,
                                'round_number', tr2.round_number,
                                'round_name', r2.name,
                                'round_date', r2.start_date,
                                'start_time', r2.start_time,
                                'is_final_round', tr2.is_final_round,
                                'is_complete', COALESCE(r2.is_complete, false)
                            ) ORDER BY tr2.round_number
                        )
                        FROM tournament_rounds tr2
                        JOIN rounds r2 ON r2.id = tr2.round_id
                        WHERE tr2.tournament_id = t.id
                    ),
                    '[]'::json
                ) AS tournament_rounds,
                COALESCE(
                    (
                        SELECT array_agg(DISTINCT COALESCE(a.first_name || ' ' || a.last_name, a.username))
                        FROM tournament_scorer_permissions p
                        JOIN accounts a ON a.id = p.account_id
                        WHERE p.tournament_id = t.id
                          AND p.is_active = true
                          AND p.status = 'approved'
                          AND EXISTS (
                              SELECT 1
                              FROM tournament_registrations r2
                              LEFT JOIN tournament_registration_roles r3
                                ON r3.registration_id = r2.id AND r3.is_active = true
                              WHERE r2.tournament_id = t.id
                                AND r2.account_id = p.account_id
                                AND (
                                    r2.registration_role IN ('marshal', 'official')
                                    OR r3.role IN ('marshal', 'official')
                                )
                          )
                    ),
                    ARRAY[]::varchar[]
                ) AS marshal_names
            FROM tournament_registrations tr
            JOIN tournaments t ON t.id = tr.tournament_id
            LEFT JOIN tournament_registration_roles trr
                ON trr.registration_id = tr.id AND trr.is_active = true
            WHERE tr.account_id = $1
            GROUP BY tr.id, t.id
            ORDER BY t.start_date DESC
            """,
            (account_id,),
        )
        return [dict(r) for r in (rows or [])]

    async def get_registration_roles(self, registration_id: str) -> List[str]:
        rows = await self.db.select(
            """
            SELECT role
            FROM tournament_registration_roles
            WHERE registration_id = $1 AND is_active = true
            ORDER BY role ASC
            """,
            (registration_id,),
        )
        return [str(r.get("role")) for r in (rows or []) if r.get("role")]

    async def get_registration_roles_for_tournament(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        return await self.db.select(
            """
            SELECT registration_id, account_id, role
            FROM tournament_registration_roles
            WHERE tournament_id = $1 AND is_active = true
            ORDER BY registration_id, role
            """,
            (tournament_id,),
        )

    async def sync_registration_roles(
        self,
        registration_id: str,
        tournament_id: str,
        account_id: str,
        roles: List[str],
    ) -> None:
        normalized = sorted({str(role).strip().lower() for role in (roles or []) if str(role).strip()})
        if not normalized:
            return
        await self.db.commit(
            """
            UPDATE tournament_registration_roles
            SET is_active = false, updated_at = NOW()
            WHERE registration_id = $1
              AND role <> ALL($2::text[])
            """,
            (registration_id, normalized),
        )
        for role in normalized:
            await self.db.commit(
                """
                INSERT INTO tournament_registration_roles (
                    registration_id, tournament_id, account_id, role, is_active
                ) VALUES ($1, $2, $3, $4, true)
                ON CONFLICT (registration_id, role)
                DO UPDATE SET
                    is_active = true,
                    updated_at = NOW()
                """,
                (registration_id, tournament_id, account_id, role),
            )

    async def get_team_ids_for_account_in_tournament(
        self, tournament_id: str, account_id: str
    ) -> List[str]:
        query = """
            SELECT ttm.team_id
            FROM tournament_team_members ttm
            INNER JOIN tournament_teams tt ON tt.id = ttm.team_id
            WHERE tt.tournament_id = $1 AND ttm.account_id = $2
        """
        rows = await self.db.select(query, (tournament_id, account_id))
        return [str(r["team_id"]) for r in (rows or [])]

    async def create_tournament_scorer_permissions(
        self, permissions: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Bulk-insert scorer permissions and return the created rows (with id),
        preserving input order so callers can attach per-permission holes."""
        if not permissions:
            return []
        created = await self.create_data(
            "tournament_scorer_permissions", permissions, returning=["id"]
        )
        if created is None:
            return []
        return created if isinstance(created, list) else [created]

    async def insert_scorer_permission_holes(
        self, permission_id: str, hole_numbers: List[int]
    ) -> None:
        """Insert the per-hole restriction rows for a single permission.

        An empty hole_numbers list is a no-op, which is how a permission is left
        unrestricted (all holes)."""
        rows = [
            {"permission_id": permission_id, "hole_number": int(hole)}
            for hole in (hole_numbers or [])
        ]
        if not rows:
            return
        await self.create_data(
            "tournament_scorer_permission_holes", rows, returning=None
        )

    async def get_scorer_permission_holes(self, permission_id: str) -> List[int]:
        rows = await self.db.select(
            """
            SELECT hole_number
            FROM tournament_scorer_permission_holes
            WHERE permission_id = $1
            ORDER BY hole_number ASC
            """,
            (permission_id,),
        )
        return [int(r["hole_number"]) for r in (rows or [])]

    async def clear_tournament_scorer_permissions_for_registration(
        self, registration_id: str
    ) -> None:
        await self.db.commit(
            "DELETE FROM tournament_scorer_permissions WHERE registration_id = $1",
            (registration_id,),
        )

    async def revoke_tournament_scorer_permissions_for_registration(
        self, registration_id: str, actor_account_id: Optional[str] = None
    ) -> None:
        await self.db.commit(
            """
            UPDATE tournament_scorer_permissions
            SET status = 'revoked', is_active = false, approved_by = COALESCE($2, approved_by), updated_at = NOW()
            WHERE registration_id = $1 AND status <> 'revoked'
            """,
            (registration_id, actor_account_id),
        )

    async def get_marshal_roster(self, tournament_id: str) -> List[Dict[str, Any]]:
        """Every confirmed marshal/official on a tournament with the holes they
        cover. `all_holes` means no hole restriction (whole field, or no scope
        set yet, which defaults to the whole field)."""
        rows = await self.db.select(
            """
            SELECT
                tr.account_id,
                COALESCE(NULLIF(TRIM(COALESCE(a.first_name, '') || ' ' || COALESCE(a.last_name, '')), ''), a.username) AS name,
                tr.registration_role AS role,
                COALESCE((
                    SELECT array_agg(DISTINCT h.hole_number ORDER BY h.hole_number)
                    FROM tournament_scorer_permissions p
                    JOIN tournament_scorer_permission_holes h ON h.permission_id = p.id
                    WHERE p.tournament_id = tr.tournament_id AND p.account_id = tr.account_id
                      AND p.is_active = true AND p.status = 'approved'
                ), ARRAY[]::smallint[]) AS hole_numbers,
                (
                    NOT EXISTS (
                        SELECT 1 FROM tournament_scorer_permissions p
                        WHERE p.tournament_id = tr.tournament_id AND p.account_id = tr.account_id
                          AND p.is_active = true AND p.status = 'approved'
                    )
                    OR EXISTS (
                        SELECT 1 FROM tournament_scorer_permissions p
                        WHERE p.tournament_id = tr.tournament_id AND p.account_id = tr.account_id
                          AND p.is_active = true AND p.status = 'approved'
                          AND NOT EXISTS (SELECT 1 FROM tournament_scorer_permission_holes h WHERE h.permission_id = p.id)
                    )
                ) AS all_holes
            FROM tournament_registrations tr
            JOIN accounts a ON a.id = tr.account_id
            WHERE tr.tournament_id = $1
              AND tr.status = 'confirmed'
              AND (
                tr.registration_role IN ('marshal', 'official')
                OR EXISTS (
                    SELECT 1 FROM tournament_registration_roles trr
                    WHERE trr.registration_id = tr.id AND trr.is_active = true
                      AND trr.role IN ('marshal', 'official')
                )
              )
            """,
            (tournament_id,),
        )
        roster = []
        for r in rows or []:
            holes = sorted(int(h) for h in (r.get("hole_numbers") or []))
            roster.append({
                "account_id": str(r["account_id"]),
                "name": r.get("name") or "Marshal",
                "role": r.get("role"),
                "holes": holes,
                "all_holes": bool(r.get("all_holes")),
            })
        roster.sort(key=lambda m: (m["all_holes"], m["holes"][0] if m["holes"] else 99, m["name"].lower()))
        return roster

    async def get_tournament_scorer_permissions_for_account(
        self, tournament_id: str, account_id: str
    ) -> List[Dict[str, Any]]:
        return await self.get_tournament_scorer_permissions_for_accounts(tournament_id, [account_id])

    async def get_tournament_scorer_permissions_for_accounts(
        self, tournament_id: str, account_ids: List[str]
    ) -> List[Dict[str, Any]]:
        if not account_ids:
            return []
        query = """
            SELECT
                tsp.id,
                tsp.tournament_id,
                tsp.registration_id,
                tsp.account_id,
                tsp.scope_type,
                tsp.team_id,
                tsp.player_account_id,
                tsp.is_active,
                tsp.approved_by,
                tsp.approved_at,
                tsp.created_at,
                tsp.updated_at,
                tt.team_name,
                pa.first_name AS player_first_name,
                pa.last_name AS player_last_name,
                COALESCE(
                    (
                        SELECT array_agg(h.hole_number ORDER BY h.hole_number)
                        FROM tournament_scorer_permission_holes h
                        WHERE h.permission_id = tsp.id
                    ),
                    ARRAY[]::smallint[]
                ) AS hole_numbers
            FROM tournament_scorer_permissions tsp
            LEFT JOIN tournament_teams tt ON tt.id = tsp.team_id
            LEFT JOIN accounts pa ON pa.id = tsp.player_account_id
            WHERE tsp.tournament_id = $1
              AND tsp.account_id = ANY($2::uuid[])
              AND tsp.is_active = true
              AND tsp.status = 'approved'
            ORDER BY tsp.created_at ASC
        """
        rows = await self.db.select(query, (tournament_id, account_ids))
        for row in rows or []:
            if isinstance(row, dict):
                row["hole_numbers"] = [
                    int(h) for h in (row.get("hole_numbers") or [])
                ]
        return rows

    async def get_tournament_scorer_permissions(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT
                tsp.id,
                tsp.tournament_id,
                tsp.registration_id,
                tsp.account_id,
                tsp.scope_type,
                tsp.team_id,
                tsp.player_account_id,
                tsp.is_active,
                tsp.approved_by,
                tsp.approved_at,
                tsp.created_at,
                tsp.updated_at,
                tt.team_name,
                pa.first_name AS player_first_name,
                pa.last_name AS player_last_name,
                ma.first_name AS marshal_first_name,
                ma.last_name AS marshal_last_name,
                ma.username AS marshal_username
            FROM tournament_scorer_permissions tsp
            LEFT JOIN tournament_teams tt ON tt.id = tsp.team_id
            LEFT JOIN accounts pa ON pa.id = tsp.player_account_id
            LEFT JOIN accounts ma ON ma.id = tsp.account_id
            WHERE tsp.tournament_id = $1
              AND tsp.is_active = true
              AND tsp.status = 'approved'
            ORDER BY tsp.created_at ASC
        """
        return await self.db.select(query, (tournament_id,))

    async def get_round_score_row(
        self, round_id: str, account_id: str, hole_number: int
    ) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT *
            FROM round_scores
            WHERE round_id = $1 AND account_id = $2 AND hole_number = $3
            LIMIT 1
            """,
            (round_id, account_id, hole_number),
        )
        return rows[0] if rows else None

    async def get_round_score_row_for_update(
        self, round_id: str, account_id: str, hole_number: int
    ) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT *
            FROM round_scores
            WHERE round_id = $1 AND account_id = $2 AND hole_number = $3
            FOR UPDATE
            LIMIT 1
            """,
            (round_id, account_id, hole_number),
        )
        return rows[0] if rows else None

    async def insert_round_score_with_version(
        self,
        round_id: str,
        account_id: str,
        hole_number: int,
        strokes: int,
        entered_by: str,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.db.commit(
            """
            INSERT INTO round_scores
                (round_id, account_id, hole_number, strokes, entered_by, notes, score_version)
            VALUES
                ($1, $2, $3, $4, $5, $6, 1)
            RETURNING *
            """,
            (round_id, account_id, hole_number, strokes, entered_by, notes),
        )

    async def update_round_score_with_version(
        self,
        score_id: str,
        strokes: int,
        entered_by: str,
        notes: Optional[str] = None,
        expected_score_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        if expected_score_version is None:
            return await self.db.commit(
                """
                UPDATE round_scores
                SET
                    strokes = $2,
                    entered_by = $3,
                    notes = $4,
                    score_version = score_version + 1,
                    updated_at = NOW()
                WHERE id = $1
                RETURNING *
                """,
                (score_id, strokes, entered_by, notes),
            )

        rows = await self.db.select(
            """
            UPDATE round_scores
            SET
                strokes = $2,
                entered_by = $3,
                notes = $4,
                score_version = score_version + 1,
                updated_at = NOW()
            WHERE id = $1
              AND score_version = $5
            RETURNING *
            """,
            (score_id, strokes, entered_by, notes, int(expected_score_version)),
        )
        return rows[0] if rows else None

    async def create_tournament_score_event(
        self,
        tournament_id: str,
        round_id: str,
        actor_account_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return await self.db.commit(
            """
            INSERT INTO tournament_score_events
                (tournament_id, round_id, actor_account_id, event_type, payload)
            VALUES
                ($1, $2, $3, 'score_update', $4)
            RETURNING *
            """,
            (tournament_id, round_id, actor_account_id, json.dumps(payload)),
        )

    async def get_tournament_score_events(
        self, tournament_id: str, since_seq: int = 0, limit: int = 200
    ) -> List[Dict[str, Any]]:
        limit = min(max(int(limit), 1), 1000)
        return await self.db.select(
            """
            SELECT id, tournament_id, round_id, actor_account_id, event_type, sequence, payload, created_at
            FROM tournament_score_events
            WHERE tournament_id = $1
              AND sequence > $2
            ORDER BY sequence ASC
            LIMIT $3
            """,
            (tournament_id, since_seq, limit),
        )

    async def count_recent_score_events_for_actor(
        self, tournament_id: str, actor_account_id: str, window_seconds: int = 60
    ) -> int:
        rows = await self.db.select(
            """
            SELECT COUNT(*)::int AS total
            FROM tournament_score_events
            WHERE tournament_id = $1
              AND actor_account_id = $2
              AND created_at >= (NOW() - make_interval(secs => $3))
            """,
            (tournament_id, actor_account_id, int(window_seconds)),
        )
        return int(rows[0]["total"]) if rows else 0

    async def create_tournament_score_audit_log(
        self,
        tournament_id: str,
        round_id: str,
        account_id: str,
        hole_number: int,
        actor_account_id: str,
        old_strokes: Optional[int],
        new_strokes: int,
        old_version: Optional[int],
        new_version: int,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        await self.db.commit(
            """
            INSERT INTO tournament_score_audit_logs
                (tournament_id, round_id, account_id, hole_number, actor_account_id,
                 old_strokes, new_strokes, old_version, new_version, reason, metadata)
            VALUES
                ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
            """,
            (
                tournament_id,
                round_id,
                account_id,
                hole_number,
                actor_account_id,
                old_strokes,
                new_strokes,
                old_version,
                new_version,
                reason,
                json.dumps(metadata or {}),
            ),
        )

    async def get_tournament_confirmed_participants(self, tournament_id: str) -> List[Dict[str, Any]]:
        return await self.db.select(
            """
            SELECT tr.account_id, a.first_name, a.last_name, a.username
            FROM tournament_registrations tr
            JOIN accounts a ON a.id = tr.account_id
            WHERE tr.tournament_id = $1
              AND tr.status = 'confirmed'
              AND (
                COALESCE(tr.registration_role, 'player') = 'player'
                OR EXISTS (
                    SELECT 1
                    FROM tournament_registration_roles trr
                    WHERE trr.registration_id = tr.id
                      AND trr.is_active = true
                      AND trr.role = 'player'
                )
              )
            ORDER BY a.last_name, a.first_name
            """,
            (tournament_id,),
        )

    async def get_tournament_team_scope_targets(
        self, tournament_id: str, scorer_account_id: str
    ) -> List[Dict[str, Any]]:
        return await self.db.select(
            """
            SELECT DISTINCT
                tsp.team_id,
                tt.team_name,
                ttm.account_id AS player_account_id,
                a.first_name,
                a.last_name
            FROM tournament_scorer_permissions tsp
            JOIN tournament_teams tt ON tt.id = tsp.team_id
            JOIN tournament_team_members ttm ON ttm.team_id = tsp.team_id
            JOIN accounts a ON a.id = ttm.account_id
            WHERE tsp.tournament_id = $1
              AND tsp.account_id = $2
              AND tsp.scope_type = 'team'
              AND tsp.status = 'approved'
              AND tsp.is_active = true
            ORDER BY tt.team_name, a.last_name, a.first_name
            """,
            (tournament_id, scorer_account_id),
        )

    async def get_tournament_teams(self, tournament_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                tt.id,
                tt.tournament_id,
                tt.team_name,
                tt.status,
                tt.created_at,
                tt.updated_at,
                COALESCE(
                    json_agg(
                        json_build_object(
                            'id', ttm.id,
                            'account_id', ttm.account_id,
                            'role', ttm.role,
                            'joined_at', ttm.joined_at,
                            'first_name', a.first_name,
                            'last_name', a.last_name,
                            'phone_number', a.phone_number,
                            'username', a.username,
                            'profile_image_url', a.profile_image_url,
                            'handicap', COALESCE(CASE WHEN g.handicap_source IN ('self_declared', 'staff', 'request_approved') THEN g.handicap ELSE NULLIF(g.handicap, 0.0) END, treg.handicap_at_registration)
                        ) ORDER BY 
                            CASE ttm.role 
                                WHEN 'captain' THEN 1 
                                ELSE 2 
                            END
                    ) FILTER (WHERE ttm.id IS NOT NULL),
                    '[]'::json
                ) as members
            FROM tournament_teams tt
            LEFT JOIN tournament_team_members ttm ON tt.id = ttm.team_id
            LEFT JOIN accounts a ON ttm.account_id = a.id
            LEFT JOIN golfers g ON g.account_id = a.id
            LEFT JOIN tournament_registrations treg
              ON treg.tournament_id = tt.tournament_id
             AND treg.account_id = a.id
            WHERE tt.tournament_id = $1
            GROUP BY tt.id, tt.tournament_id, tt.team_name, tt.status, tt.created_at, tt.updated_at
            ORDER BY tt.created_at ASC
        """
        result = await self.db.select(query, (tournament_id,))
        normalized = []
        for row in result or []:
            members = row.get("members")
            if isinstance(members, str):
                try:
                    row["members"] = json.loads(members)
                except Exception:
                    pass
            normalized.append(row)
        return normalized

    async def check_team_membership(self, tournament_id: str, account_id: str) -> Optional[str]:
        """Returns existing team_id if member belongs to a team in the tournament."""
        query = """
            SELECT ttm.team_id
            FROM tournament_team_members ttm
            JOIN tournament_teams tt ON tt.id = ttm.team_id
            WHERE tt.tournament_id = $1 AND ttm.account_id = $2
            LIMIT 1
        """
        existing = await self.db.select(query, (tournament_id, account_id))
        return str(existing[0]["team_id"]) if existing else None

    async def remove_team_member(self, team_id: str, account_id: str):
        await self.db.commit(
            "DELETE FROM tournament_team_members WHERE team_id = $1 AND account_id = $2",
            (team_id, account_id),
        )

    async def get_rounds_list(self, tournament_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                tr.round_number,
                tr.round_id,
                r.name as round_name,
                r.start_date as round_date,
                r.is_complete
            FROM tournament_rounds tr
            INNER JOIN rounds r ON tr.round_id = r.id
            WHERE tr.tournament_id = $1
            ORDER BY tr.round_number ASC
        """
        return await self.db.select(query, (tournament_id,))

    async def get_round_team_leaderboard(self, tournament_id: str, round_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                tt.id as team_id,
                tt.team_name,
                ttm.account_id,
                SUM(rs.strokes) as round_score,
                a.first_name,
                a.last_name,
                a.username,
                a.profile_image_url,
                g.handicap
            FROM tournament_teams tt
            INNER JOIN tournament_team_members ttm ON tt.id = ttm.team_id
            INNER JOIN round_scores rs ON rs.round_id = $1 AND rs.account_id = ttm.account_id
            INNER JOIN accounts a ON ttm.account_id = a.id
            LEFT JOIN golfers g ON a.id = g.account_id
            WHERE tt.tournament_id = $2
            GROUP BY tt.id, tt.team_name, ttm.account_id, a.first_name, 
                        a.last_name, a.username, a.profile_image_url, g.handicap
            ORDER BY round_score ASC
        """
        return await self.db.select(query, (round_id, tournament_id))

    async def get_round_individual_leaderboard(self, tournament_id: str, round_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                treg.account_id,
                SUM(rs.strokes) as round_score,
                a.first_name,
                a.last_name,
                a.username,
                a.profile_image_url,
                g.handicap
            FROM tournament_registrations treg
            INNER JOIN accounts a ON treg.account_id = a.id
            LEFT JOIN golfers g ON a.id = g.account_id
            LEFT JOIN round_scores rs
                ON rs.account_id = treg.account_id
               AND rs.round_id = $2
            WHERE treg.tournament_id = $1
              AND treg.status = 'confirmed'
              AND (
                COALESCE(treg.registration_role, 'player') = 'player'
                OR EXISTS (
                    SELECT 1
                    FROM tournament_registration_roles trr
                    WHERE trr.registration_id = treg.id
                      AND trr.is_active = true
                      AND trr.role = 'player'
                )
              )
            GROUP BY treg.account_id, a.first_name, a.last_name, 
                        a.username, a.profile_image_url, g.handicap
            ORDER BY round_score ASC NULLS LAST, treg.account_id
        """
        return await self.db.select(query, (tournament_id, round_id))

    async def get_overall_team_leaderboard(self, tournament_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                tt.id as team_id,
                ttm.account_id,
                tr.total_score,
                tr.total_score_relative_to_par,
                tr.position,
                tr.rounds_played,
                tr.status as final_status,
                tt.team_name,
                a.first_name,
                a.last_name,
                a.username,
                a.profile_image_url,
                g.handicap
            FROM tournament_results tr
            INNER JOIN tournament_teams tt ON tr.team_id = tt.id
            INNER JOIN tournament_team_members ttm ON tt.id = ttm.team_id
            INNER JOIN accounts a ON ttm.account_id = a.id
            LEFT JOIN golfers g ON a.id = g.account_id
            WHERE tr.tournament_id = $1
            ORDER BY tr.position ASC NULLS LAST, tr.total_score ASC, ttm.account_id
        """
        return await self.db.select(query, (tournament_id,))

    async def get_overall_individual_leaderboard(self, tournament_id: str, round_number: Optional[int] = None) -> List[Dict[str, Any]]:
        params = [tournament_id]
        query = """
            SELECT 
                treg.account_id,
                SUM(rs.strokes) as total_score,
                NULL as total_score_relative_to_par,
                NULL as position,
                COUNT(DISTINCT CASE WHEN rs.account_id IS NOT NULL THEN tr.round_id END) as rounds_played,
                'completed' as final_status,
                a.first_name,
                a.last_name,
                a.username,
                a.profile_image_url,
                g.handicap
            FROM tournament_registrations treg
            INNER JOIN accounts a ON treg.account_id = a.id
            LEFT JOIN golfers g ON a.id = g.account_id
            LEFT JOIN tournament_rounds tr ON tr.tournament_id = treg.tournament_id
            LEFT JOIN round_scores rs
                ON rs.round_id = tr.round_id
               AND rs.account_id = treg.account_id
            WHERE treg.tournament_id = $1
              AND treg.status = 'confirmed'
              AND (
                COALESCE(treg.registration_role, 'player') = 'player'
                OR EXISTS (
                    SELECT 1
                    FROM tournament_registration_roles trr
                    WHERE trr.registration_id = treg.id
                      AND trr.is_active = true
                      AND trr.role = 'player'
                )
              )
        """
        if round_number:
            query += " AND tr.round_number = $2"
            params.append(round_number)

        query += """
            GROUP BY treg.account_id, a.first_name, a.last_name, a.username, 
                        a.profile_image_url, g.handicap
            ORDER BY total_score ASC NULLS LAST, treg.account_id
        """
        return await self.db.select(query, tuple(params))

    async def get_tournament_scoreboard_participants(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT
                tr.account_id,
                a.first_name,
                a.last_name,
                -- Name used for this tournament only (e.g. the draw sheet's spelling).
                NULLIF(TRIM(tr.registration_metadata->>'display_name'), '') AS display_name_override,
                a.gender,
                (tr.registration_metadata->>'veteran' = 'true') AS veteran,
                NULLIF(TRIM(tr.registration_metadata->>'entry_status'), '') AS entry_status_override,
                a.phone_number,
                a.username,
                a.tybid,
                a.profile_image_url,
                g.handicap,
                tr.handicap_at_registration,
                tr.playing_handicap,
                -- Net scoring uses the handicap frozen at registration; the
                -- live index only for legacy rows that never froze one.
                COALESCE(tr.handicap_at_registration, CASE WHEN g.handicap_source IN ('self_declared', 'staff', 'request_approved') THEN g.handicap ELSE NULLIF(g.handicap, 0.0) END) AS effective_handicap,
                EXISTS (
                    SELECT 1
                    FROM round_participants rp
                    INNER JOIN tournament_rounds tro ON tro.round_id = rp.round_id
                    WHERE tro.tournament_id = tr.tournament_id
                      AND rp.account_id = tr.account_id
                      AND rp.status = 'withdrawn'
                ) AS is_withdrawn
            FROM tournament_registrations tr
            INNER JOIN accounts a ON a.id = tr.account_id
            LEFT JOIN golfers g ON g.account_id = tr.account_id
            WHERE tr.tournament_id = $1
              AND tr.status = 'confirmed'
              AND (
                COALESCE(tr.registration_role, 'player') = 'player'
                OR EXISTS (
                    SELECT 1
                    FROM tournament_registration_roles trr
                    WHERE trr.registration_id = tr.id
                      AND trr.is_active = true
                      AND trr.role = 'player'
                )
              )
            ORDER BY a.last_name ASC, a.first_name ASC
        """
        return await self.db.select(query, (tournament_id,))

    async def get_tournament_rounds_for_scoreboard(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT
                tr.round_id,
                tr.round_number,
                r.hole_count,
                r.is_complete,
                r.scorecard_id,
                r.name AS round_name
            FROM tournament_rounds tr
            INNER JOIN rounds r ON r.id = tr.round_id
            WHERE tr.tournament_id = $1
            ORDER BY tr.round_number ASC
        """
        return await self.db.select(query, (tournament_id,))

    async def get_tournament_scoreboard_round_summaries(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        query = """
            WITH t_rounds AS (
                SELECT
                    tr.round_id,
                    tr.round_number,
                    r.hole_count,
                    r.is_complete,
                    r.scorecard_id
                FROM tournament_rounds tr
                INNER JOIN rounds r ON r.id = tr.round_id
                WHERE tr.tournament_id = $1
            ),
            confirmed AS (
                SELECT tr.account_id
                FROM tournament_registrations tr
                WHERE tr.tournament_id = $1
                  AND tr.status = 'confirmed'
                  AND (
                    COALESCE(tr.registration_role, 'player') = 'player'
                    OR EXISTS (
                        SELECT 1
                        FROM tournament_registration_roles trr
                        WHERE trr.registration_id = tr.id
                          AND trr.is_active = true
                          AND trr.role = 'player'
                    )
                  )
            ),
            hole_par AS (
                SELECT
                    tr.round_id,
                    h.hole_number,
                    h.par
                FROM t_rounds tr
                INNER JOIN scorecard_holes sh ON sh.scorecard_id = tr.scorecard_id
                INNER JOIN holes h ON h.id = sh.hole_id
            ),
            round_total_par AS (
                SELECT
                    hp.round_id,
                    COALESCE(SUM(hp.par), 0) AS total_par
                FROM hole_par hp
                GROUP BY hp.round_id
            )
            SELECT
                c.account_id,
                tr.round_id,
                tr.round_number,
                tr.hole_count,
                tr.is_complete,
                COALESCE(rtp.total_par, 0) AS total_par,
                COALESCE(SUM(rs.strokes), 0) AS round_strokes,
                COALESCE(SUM(hp.par), 0) AS par_played,
                COUNT(rs.hole_number) AS holes_played,
                MAX(rs.hole_number) AS thru_hole
            FROM confirmed c
            CROSS JOIN t_rounds tr
            LEFT JOIN round_total_par rtp
                ON rtp.round_id = tr.round_id
            LEFT JOIN round_scores rs
                ON rs.round_id = tr.round_id
               AND rs.account_id = c.account_id
            LEFT JOIN hole_par hp
                ON hp.round_id = tr.round_id
               AND hp.hole_number = rs.hole_number
            GROUP BY
                c.account_id,
                tr.round_id,
                tr.round_number,
                tr.hole_count,
                tr.is_complete,
                rtp.total_par
            ORDER BY tr.round_number ASC, c.account_id
        """
        return await self.db.select(query, (tournament_id,))

    async def get_tournament_scoreboard_hole_scores(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        query = """
            WITH t_rounds AS (
                SELECT
                    tr.round_id,
                    tr.round_number,
                    r.scorecard_id
                FROM tournament_rounds tr
                INNER JOIN rounds r ON r.id = tr.round_id
                WHERE tr.tournament_id = $1
            ),
            confirmed AS (
                SELECT tr.account_id
                FROM tournament_registrations tr
                WHERE tr.tournament_id = $1
                  AND tr.status = 'confirmed'
                  AND (
                    COALESCE(tr.registration_role, 'player') = 'player'
                    OR EXISTS (
                        SELECT 1
                        FROM tournament_registration_roles trr
                        WHERE trr.registration_id = tr.id
                          AND trr.is_active = true
                          AND trr.role = 'player'
                    )
                  )
            ),
            hole_par AS (
                SELECT
                    tr.round_id,
                    h.hole_number,
                    h.par,
                    h.stroke_index
                FROM t_rounds tr
                INNER JOIN scorecard_holes sh ON sh.scorecard_id = tr.scorecard_id
                INNER JOIN holes h ON h.id = sh.hole_id
            )
            SELECT
                rs.account_id,
                tr.round_id,
                tr.round_number,
                rs.hole_number,
                rs.strokes,
                hp.par,
                hp.stroke_index,
                rs.updated_at
            FROM round_scores rs
            INNER JOIN t_rounds tr ON tr.round_id = rs.round_id
            INNER JOIN confirmed c ON c.account_id = rs.account_id
            LEFT JOIN hole_par hp
              ON hp.round_id = rs.round_id
             AND hp.hole_number = rs.hole_number
            ORDER BY rs.account_id, tr.round_number, rs.hole_number
        """
        return await self.db.select(query, (tournament_id,))
