"""
Round Repository
"""
import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from oguild.response import Error

from src import Database, logger
from src.core.manager import BaseManager
from src.modules.round.util import serialize_settings_value


class RoundRepository:
    def __init__(self, db: Database):
        self.db = db

    async def _insert(self, table: str, data: Dict[str, Any]) -> Dict[str, Any]:
        # Keys come from request bodies: never let one become SQL.
        columns = [BaseManager._assert_safe_identifier(c, "field") for c in data.keys()]
        values = list(data.values())
        placeholders = [f"${i+1}" for i in range(len(values))]
        query = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(placeholders)}) RETURNING *"
        return await self.db.commit(query, tuple(values))

    async def _update(self, table: str, record_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        # Keys come from request bodies: never let one become SQL.
        columns = [BaseManager._assert_safe_identifier(c, "field") for c in data.keys()]
        values = list(data.values())
        set_clause = ", ".join([f"{col} = ${i+2}" for i, col in enumerate(columns)])
        query = f"UPDATE {table} SET {set_clause} WHERE id = $1 RETURNING *"
        return await self.db.commit(query, (record_id, *values))

    async def create_round(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new round record.
        """
        # Remove fields that don't belong to rounds table
        clean_data = data.copy()
        clean_data.pop("participants", None)
        
        result = await self._insert("rounds", clean_data)
        if isinstance(result, list):
            return result[0]
        return result

    async def update_round(self, round_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Update an existing round record.
        """
        result = await self._update("rounds", round_id, data)
        if isinstance(result, list):
            return result[0]
        return result

    async def get_round(self, round_id: str) -> Optional[Dict[str, Any]]:
        """
        Get round by ID.
        """
        query = "SELECT * FROM rounds WHERE id = $1"
        result = await self.db.select(query, (round_id,))
        if result:
            return dict(result[0])
        return None

    async def get_tee_time_booking(self, booking_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a tee-time booking with its tee time. A round is played by the
        whole flight: players_count and player_account_ids cover every
        confirmed booking on the same tee time (bookers and named players).
        """
        query = """
            SELECT
                ttb.id,
                ttb.account_id,
                ttb.booking_reference,
                ttb.booking_status,
                ttb.tee_time_id,
                GREATEST(ttb.players_count, (
                    SELECT COALESCE(SUM(fb.players_count), 0)
                    FROM tee_time_bookings fb
                    WHERE fb.tee_time_id = ttb.tee_time_id
                      AND fb.booking_status IN ('success', 'confirmed')
                )) AS players_count,
                tt.tee_date,
                tt.tee_time,
                tt.is_cancelled AS tee_time_cancelled,
                COALESCE(
                    ARRAY(
                        SELECT fb.account_id::text
                        FROM tee_time_bookings fb
                        WHERE fb.tee_time_id = ttb.tee_time_id
                          AND fb.booking_status IN ('success', 'confirmed')
                        UNION
                        SELECT ttbp.account_id::text
                        FROM tee_time_booking_players ttbp
                        JOIN tee_time_bookings fb ON fb.id = ttbp.booking_id
                        WHERE (fb.id = ttb.id OR (fb.tee_time_id = ttb.tee_time_id
                               AND fb.booking_status IN ('success', 'confirmed')))
                          AND ttbp.account_id IS NOT NULL
                    ),
                    ARRAY[]::text[]
                ) AS player_account_ids
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON tt.id = ttb.tee_time_id
            WHERE ttb.id = $1
        """
        result = await self.db.select(query, (str(booking_id),))
        if result:
            return dict(result[0])
        return None

    async def get_open_round_for_booking(self, booking_id: str) -> Optional[Dict[str, Any]]:
        """The round on this booking's tee time (open first, else the
        finished one), if any: one round per flight."""
        result = await self.db.select(
            """
            SELECT id, name, created_by, created_at, is_complete
            FROM rounds
            WHERE tee_time_booking_id IN (
                SELECT fb.id FROM tee_time_bookings fb
                WHERE fb.tee_time_id = (SELECT tee_time_id FROM tee_time_bookings WHERE id = $1)
            )
            ORDER BY is_complete ASC, created_at DESC
            LIMIT 1
            """,
            (str(booking_id),),
        )
        if isinstance(result, list) and result:
            return dict(result[0])
        return None

    async def count_round_seats_taken(self, round_id: str) -> int:
        """
        Count seats a round is already using: participants who haven't
        declined, plus outstanding email guest invitations (those have no
        participant row until the invite is taken up). A withdrawn player
        keeps their seat: the booking paid for it and withdrawing doesn't
        refund it, so it can't be handed to someone else.
        """
        query = """
            SELECT
                (
                    SELECT COUNT(*)
                    FROM round_participants
                    WHERE round_id = $1
                      AND status IN ('active', 'invited', 'completed', 'withdrawn')
                )
                +
                (
                    SELECT COUNT(*)
                    FROM verification_tokens
                    WHERE token_type = 'guest_invitation'
                      AND is_used = false
                      AND (
                        account_id IS NULL
                        OR account_id NOT IN (
                            SELECT account_id FROM round_participants
                            WHERE round_id = $1
                        )
                      )
                      AND (expires_at IS NULL OR expires_at > NOW())
                      AND jsonb_typeof(metadata) = 'object'
                      AND metadata @> jsonb_build_object('round_id', $1::text)
                ) AS total
        """
        result = await self.db.select(query, (str(round_id),))
        if result:
            return int(result[0].get("total") or 0)
        return 0

    async def get_ongoing_rounds(self, limit: int = 20) -> List[Dict[str, Any]]:
        """
        List rounds that are currently in progress (not marked complete), newest
        first. Used by the live-score notification worker to discover which
        rounds are still being scored.
        """
        query = """
            SELECT id, name, type, hole_count, is_complete, created_by, created_at
            FROM rounds
            WHERE is_complete = false
            ORDER BY created_at DESC
            LIMIT $1
        """
        rows = await self.db.select(query, (limit,))
        return [dict(row) for row in rows] if rows else []

    async def get_round_live_standings(self, round_id: str) -> List[Dict[str, Any]]:
        """
        Lightweight, set-based snapshot of a round's current leaderboard: one row
        per active participant with their running gross total, holes completed
        (thru), and net of par played. Intended for composing live-score push
        notifications without the heavier per-participant enrichment used by the
        detail endpoints.
        """
        query = """
            SELECT
                rp.account_id AS account_id,
                CONCAT_WS(' ', a.first_name, a.last_name) AS name,
                COALESCE(SUM(rs.strokes), 0)::int AS gross,
                COUNT(rs.hole_number)::int AS thru,
                COALESCE(SUM(h.par), 0)::int AS par_played
            FROM round_participants rp
            JOIN accounts a ON a.id = rp.account_id
            LEFT JOIN rounds r ON r.id = rp.round_id
            LEFT JOIN round_scores rs
              ON rs.round_id = rp.round_id
             AND rs.account_id = rp.account_id
            LEFT JOIN holes h
              ON rs.hole_number = h.hole_number
             AND h.id IN (
                SELECT hole_id FROM scorecard_holes
                WHERE scorecard_id = r.scorecard_id
             )
            WHERE rp.round_id = $1
              AND rp.status = 'active'
            GROUP BY rp.account_id, a.first_name, a.last_name
            ORDER BY gross ASC
        """
        rows = await self.db.select(query, (round_id,))
        return [dict(row) for row in rows] if rows else []

    async def delete_round_cascade(self, round_id: str) -> None:
        """
        Delete a round and all associated data.
        """
        async with self.db.transaction():
            await self.db.commit(
                "DELETE FROM round_scores WHERE round_id = $1",
                (round_id,),
            )

            await self.db.commit(
                "DELETE FROM round_participants WHERE round_id = $1",
                (round_id,),
            )

            await self.db.commit(
                """
                DELETE FROM settings
                WHERE entity_type = 'round' AND entity_id = $1
                """,
                (round_id,),
            )

            await self.db.commit(
                "DELETE FROM tournament_rounds WHERE round_id = $1",
                (round_id,),
            )

            await self.db.commit(
                """
                DELETE FROM conversation_participants
                WHERE conversation_id IN (
                    SELECT id FROM conversations
                    WHERE type = 'round' AND type_id = $1
                )
                """,
                (round_id,),
            )

            await self.db.commit(
                """
                DELETE FROM conversations
                WHERE type = 'round' AND type_id = $1
                """,
                (round_id,),
            )

            await self.db.commit(
                "DELETE FROM rounds WHERE id = $1",
                (round_id,),
            )

    async def upsert_round_settings(
        self, round_id: str, round_settings: Dict[str, Any]
    ) -> None:
        """
        Update the round's settings JSONB column directly.
        """
        serialized_settings = {}
        for key, value in round_settings.items():
            serialized_settings[key] = serialize_settings_value(value)

        await self.db.commit(
            "UPDATE rounds SET settings = $2 WHERE id = $1",
            (round_id, json.dumps(serialized_settings))
        )

    async def get_round_settings(self, round_id: str) -> Dict[str, Any]:
        """
        Retrieve round settings from the round's settings JSONB column.
        """
        result = await self.db.select(
            """
            SELECT settings
            FROM rounds
            WHERE id = $1
            """,
            (round_id,),
        )

        settings = {}
        if result and result[0].get("settings"):
            setting_value = result[0]["settings"]
            if isinstance(setting_value, str):
                try:
                    settings = json.loads(setting_value) or {}
                except (json.JSONDecodeError, TypeError):
                    settings = {}
            elif isinstance(setting_value, dict):
                settings = setting_value

        return settings

    async def create_round_participants(
        self, participants_data: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Bulk create round participants.
        """
        from collections import defaultdict

        grouped_by_structure = defaultdict(list)

        for record in participants_data:
            structure_key = tuple(
                sorted(
                    [
                        k
                        for k, v in record.items()
                        if v is not None and v != "" and v != "null"
                    ]
                )
            )
            grouped_by_structure[structure_key].append(record)

        results = []
        for group_records in grouped_by_structure.values():
             for rec in group_records:
                 res = await self._insert("round_participants", rec)
                 if isinstance(res, list):
                     results.extend(res)
                 else:
                     results.append(res)
        
        return results

    async def get_round_participants_enriched(
        self, round_id: str, roles: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Get participants for a round with enriched account info.
        """
        participants_query = """
            SELECT 
                rp.id,
                rp.account_id,
                rp.status,
                rp.is_guest,
                rp.tee_box_id,
                rp.starting_hole,
                rp.green_fee_amount,
                rp.payment_id,
                rp.starter_validated_at,
                rp.starter_validated_by,
                rp.starter_validated_hole,
                rp.starter_validation_notes,
                COALESCE(rp.qr_code, p.qr_code, ttb.qr_code, pt.qr_code) as qr_code,
                a.first_name,
                a.last_name,
                a.phone_number,
                a.username,
                a.tybid,
                a.profile_image_url,
                a.gender,
                a.is_guest as account_is_guest,
                -- Tournament rounds play off the handicap frozen at
                -- registration; casual rounds off the live index.
                COALESCE(treg.handicap_at_registration, CASE WHEN g.handicap_source IN ('self_declared', 'staff', 'request_approved') THEN g.handicap ELSE NULLIF(g.handicap, 0.0) END) as handicap,
                g.playing_hcp,
                treg.playing_handicap as tournament_playing_handicap,
                p.status as payment_status,
                p.reference as payment_reference,
                ttb.id as tee_time_booking_id,
                ttb.booking_reference,
                ttb.booking_status,
                pt.id as tee_time_payment_id,
                pt.status as tee_time_payment_status,
                pt.reference as tee_time_payment_reference,
                tb.name as tee_box_name,
                tb.color as tee_box_color,
                treg.id as tournament_registration_id,
                treg.registration_number,
                treg.status as tournament_registration_status,
                treg.payment_status as tournament_payment_status,
                treg.registration_role,
                membership.membership_number,
                team.team_id,
                team.team_name,
                CASE WHEN team.team_id IS NULL THEN false ELSE true END AS in_team
            FROM round_participants rp
            JOIN accounts a ON rp.account_id = a.id
            LEFT JOIN golfers g ON a.id = g.account_id
            LEFT JOIN payments p ON rp.payment_id = p.id
            LEFT JOIN rounds r ON rp.round_id = r.id
            LEFT JOIN tournament_rounds tr ON tr.round_id = rp.round_id
            LEFT JOIN tournament_registrations treg
              ON treg.tournament_id = tr.tournament_id
             AND treg.account_id = rp.account_id
            LEFT JOIN LATERAL (
                SELECT
                    tt.id AS team_id,
                    tt.team_name
                FROM tournament_team_members ttm
                INNER JOIN tournament_teams tt ON tt.id = ttm.team_id
                WHERE ttm.account_id = rp.account_id
                  AND tr.tournament_id IS NOT NULL
                  AND tt.tournament_id = tr.tournament_id
                ORDER BY ttm.joined_at DESC
                LIMIT 1
            ) team ON TRUE
            LEFT JOIN LATERAL (
                SELECT am.membership_number
                FROM account_memberships am
                WHERE am.account_id = rp.account_id
                ORDER BY
                    CASE WHEN LOWER(COALESCE(am.status, '')) = 'active' THEN 0 ELSE 1 END,
                    am.updated_at DESC NULLS LAST,
                    am.created_at DESC
                LIMIT 1
            ) membership ON TRUE
            LEFT JOIN tee_boxes tb ON rp.tee_box_id = tb.id
            LEFT JOIN LATERAL (
                SELECT ttb_sub.*
                FROM tee_time_bookings ttb_sub
                JOIN tee_times tt_sub ON tt_sub.id = ttb_sub.tee_time_id
                WHERE ttb_sub.account_id = rp.account_id
                  AND ttb_sub.booking_status IN ('success', 'confirmed')
                  AND tt_sub.tee_date = r.start_date
                ORDER BY ttb_sub.created_at DESC
                LIMIT 1
            ) ttb ON TRUE
            LEFT JOIN payments pt ON ttb.payment_id = pt.id
            WHERE rp.round_id = $1
              AND (
                $2::text[] IS NULL
                OR (
                  tr.tournament_id IS NULL
                  AND 'player' = ANY($2::text[])
                )
                OR (
                  tr.tournament_id IS NOT NULL
                  AND treg.id IS NOT NULL
                  AND (
                    COALESCE(treg.registration_role, 'player') = ANY($2::text[])
                    OR EXISTS (
                      SELECT 1
                      FROM tournament_registration_roles trr
                      WHERE trr.registration_id = treg.id
                        AND trr.is_active = true
                        AND trr.role = ANY($2::text[])
                    )
                  )
                )
              )
            ORDER BY rp.created_at ASC
        """
        return await self.db.select(participants_query, (round_id, roles))

    async def get_participant(
        self, round_id: str, account_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get a specific participant record.
        """
        result = await self.db.select(
            "SELECT * FROM round_participants WHERE round_id = $1 AND account_id = $2",
            (round_id, account_id),
        )
        return dict(result[0]) if result else None

    async def update_participant(
        self, round_id: str, account_id: str, data: Dict[str, Any]
    ) -> None:
        """
        Update a participant record.
        """
        update_query = """
            UPDATE round_participants
            SET {fields}, updated_at = NOW()
            WHERE round_id = $1 AND account_id = $2
        """
        fields = []
        params = [round_id, account_id]
        param_idx = 3

        for key, value in data.items():
            fields.append(f"{key} = ${param_idx}")
            params.append(value)
            param_idx += 1

        if fields:
            query = update_query.format(fields=", ".join(fields))
            await self.db.commit(query, tuple(params))

    async def remove_participant_and_related_data(
        self, round_id: str, account_id: str, remove_scores: bool = True
    ) -> Tuple[Optional[str], int, bool]:
        """
        Remove participant and optionally scores. 
        Returns (participant_id, scores_removed_count, is_guest_invitation_removed)
        """
        # Find participant ID first
        participant_id_res = await self.db.select(
            "SELECT id FROM round_participants WHERE round_id=$1 AND account_id=$2",
            (round_id, account_id)
        )
        participant_id = participant_id_res[0]["id"] if participant_id_res else None
        
        scores_removed = 0
        is_guest_removed = False

        async with self.db.transaction():
            if participant_id:
                if remove_scores:
                    deleted_scores = await self.db.select(
                        """
                        DELETE FROM round_scores
                        WHERE round_id = $1 AND account_id = $2
                        RETURNING id
                        """,
                        (round_id, account_id),
                    )
                    scores_removed = len(deleted_scores) if deleted_scores else 0

                await self.db.commit(
                    "DELETE FROM round_participants WHERE id = $1",
                    (participant_id,),
                )
                
                # Remove from chat
                await self.db.commit(
                    """
                    UPDATE conversation_participants
                    SET is_active = false, updated_at = NOW()
                    WHERE conversation_id IN (
                        SELECT id FROM conversations
                        WHERE type = 'round' AND type_id = $1
                    )
                    AND user_id = $2
                    """,
                    (round_id, account_id),
                )
            else:
                # Check for guest invitation
                invitation_res = await self.db.select(
                    """
                    SELECT id 
                    FROM verification_tokens
                    WHERE account_id = $1
                        AND token_type = 'guest_invitation'
                        AND is_used = false
                        AND metadata::jsonb @> jsonb_build_object('round_id', $2::text)
                    LIMIT 1
                    """,
                    (account_id, round_id)
                )
                if invitation_res:
                    invitation_id = invitation_res[0]["id"]
                    await self.db.commit(
                        """
                        UPDATE verification_tokens
                        SET is_used = true, used_at = NOW()
                        WHERE id = $1
                        """,
                        (invitation_id,),
                    )
                    is_guest_removed = True

        return (participant_id, scores_removed, is_guest_removed)

    async def get_rounds_paginated(
        self, filters: Dict[str, Any], page: int = 1, page_size: int = 50
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        Get rounds with pagination.
        """
        account_id = filters.pop("account_id", None)
        offset = (page - 1) * page_size

        if account_id:
            base_query = """
                SELECT DISTINCT r.*
                FROM rounds r
                LEFT JOIN round_participants rp ON r.id = rp.round_id
                WHERE (r.created_by = $1 OR rp.account_id = $2)
            """
            params = [str(account_id), str(account_id)]
            param_idx = 3
        else:
            base_query = "SELECT r.* FROM rounds r WHERE 1=1"
            params = []
            param_idx = 1

        conditions = []
        allowed_filters = {
            "id": "r.id",
            "code": "r.code",
            "type": "r.type",
            "is_complete": "r.is_complete",
            "start_date": "r.start_date",
            "end_date": "r.end_date",
        }

        if str(filters.get("app_only", "")).lower() == "true":
            conditions.extend((
                "r.type IS DISTINCT FROM 'tournament'",
                "NOT EXISTS (SELECT 1 FROM tournament_rounds tr WHERE tr.round_id = r.id)",
            ))

        for key, value in filters.items():
            if key in allowed_filters:
                if key == "is_complete" and isinstance(value, str):
                    value = value.lower() in ("true", "1", "yes", "on")
                if key in ("start_date", "end_date") and isinstance(value, str):
                    value = date.fromisoformat(value[:10])  # asyncpg needs a date, not text
                
                conditions.append(f"{allowed_filters[key]} = ${param_idx}")
                params.append(value)
                param_idx += 1

        if conditions:
            connector = " AND " if "WHERE" in base_query else " WHERE "
            if account_id:
                 base_query += " AND (" + " AND ".join(conditions) + ")"
            else:
                 base_query += " AND " + " AND ".join(conditions)

        # Count total
        count_query = f"SELECT COUNT(*) as total FROM ({base_query}) as filtered_rounds"
        count_result = await self.db.select(count_query, tuple(params))
        total = count_result[0]["total"] if count_result else 0

        # Fetch data
        query = f"""
            {base_query}
            ORDER BY r.created_at DESC
            LIMIT ${param_idx} OFFSET ${param_idx + 1}
        """
        params.extend([page_size, offset])
        rounds_result = await self.db.select(query, tuple(params))

        return [dict(row) for row in rounds_result], total
    
    async def get_participants_count(self, round_id: str) -> int:
        """
        Get participant count for a round.
        """
        res = await self.db.select(
            "SELECT COUNT(*) as total FROM round_participants WHERE round_id = $1",
            (round_id,)
        )
        return res[0]["total"] if res else 0

    async def get_invited_rounds_for_guest(
            self, account_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get active guest invitations from verification_tokens.
        """
        query = """
            SELECT 
                vt.id as invitation_id,
                vt.metadata,
                vt.created_at as invited_at,
                vt.expires_at
            FROM verification_tokens vt
            WHERE vt.account_id = $1
                AND vt.token_type = 'guest_invitation'
                AND vt.is_used = false
                AND vt.expires_at > NOW()
            ORDER BY vt.created_at DESC
        """
        return await self.db.select(query, (account_id,))

    async def update_invitation_metadata_status(
        self, round_id: str, account_id: str, status: str
    ) -> None:
        """
        Update verification token metadata with the latest invitation status.
        """
        query = """
            SELECT id, metadata
            FROM verification_tokens
            WHERE token_type = 'guest_invitation'
                AND account_id = $1
                AND metadata::jsonb @> jsonb_build_object('round_id', $2::text)
                AND is_used = false
            ORDER BY created_at DESC
            LIMIT 1
        """
        rows = await self.db.select(query, (account_id, str(round_id)))
        if not rows:
            return

        token_row = dict(rows[0])
        metadata = token_row.get("metadata") or {}
        if isinstance(metadata, str):
            try:
                metadata = json.loads(metadata)
            except (json.JSONDecodeError, ValueError):
                metadata = {}

        metadata["invitation_status"] = status
        metadata["status_updated_at"] = datetime.now().isoformat()

        await self._update(
            "verification_tokens", token_row.get("id"), {"metadata": metadata}
        )
    
    async def get_round_scores(
        self, round_id: str, account_id: Optional[str] = None, hole_number: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Get scores with optional filtering.
        """
        filters = {"round_id": round_id}
        if account_id:
            filters["account_id"] = account_id
        if hole_number:
            filters["hole_number"] = hole_number
            
        query = "SELECT * FROM round_scores WHERE round_id = $1"
        params = [round_id]
        idx = 2
        
        if account_id:
            query += f" AND account_id = ${idx}"
            params.append(account_id)
            idx += 1
        
        if hole_number:
            query += f" AND hole_number = ${idx}"
            params.append(hole_number)
            idx += 1
            
        return await self.db.select(query, tuple(params))

    async def get_round_scores_enriched(
        self, round_id: str, account_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get scores enriched with hole and tee box info.
        """
        query = """
            SELECT 
                rs.*,
                h.par,
                h.stroke_index,
                COALESCE(tg.meters, 0) as metres_gents,
                COALESCE(tl.meters, 0) as metres_ladies
            FROM round_scores rs
            JOIN rounds r ON rs.round_id = r.id
            JOIN holes h ON rs.hole_number = h.hole_number AND h.id IN (
                SELECT hole_id FROM scorecard_holes WHERE scorecard_id = r.scorecard_id
            )
            LEFT JOIN tee_box_holes tg ON tg.hole_id = h.id AND tg.tee_box_id = (SELECT id FROM tee_boxes WHERE name = 'Gents' LIMIT 1)
            LEFT JOIN tee_box_holes tl ON tl.hole_id = h.id AND tl.tee_box_id = (SELECT id FROM tee_boxes WHERE name = 'Ladies' LIMIT 1)
            WHERE rs.round_id = $1
        """
        params = [round_id]
        if account_id:
            query += " AND rs.account_id = $2"
            params.append(account_id)
        
        query += " ORDER BY rs.hole_number ASC"
        return await self.db.select(query, tuple(params))

    async def upsert_round_score(self, score_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Upsert a round score. 
        """
        existing = await self.get_round_scores(
            score_data["round_id"], 
            score_data["account_id"], 
            score_data["hole_number"]
        )
        expected_version = score_data.pop("expected_score_version", None)
        if expected_version is not None:
            expected_version = int(expected_version)
        
        if existing:
            if expected_version is not None:
                current_version = int(existing[0].get("score_version") or 1)
                if current_version != expected_version:
                    raise Error(
                        f"Score version conflict. expected={expected_version}, current={current_version}",
                        409,
                    )
            score_id = existing[0]["id"]
            result = await self.db.commit(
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
                (
                    score_id,
                    score_data["strokes"],
                    score_data.get("entered_by"),
                    score_data.get("notes"),
                ),
            )
        else:
            result = await self._insert("round_scores", score_data)
        
        if isinstance(result, list):
             return result[0]
        return result

    async def delete_round_score(
        self, round_id: str, account_id: str, hole_number: int
    ) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            DELETE FROM round_scores
            WHERE round_id = $1
              AND account_id = $2
              AND hole_number = $3
            RETURNING *
            """,
            (round_id, account_id, hole_number),
        )
        if not rows:
            return None
        return rows[0]

    async def create_round_score_audit_log(
        self,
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
            INSERT INTO round_score_audit_logs
                (round_id, account_id, hole_number, actor_account_id, old_strokes, new_strokes,
                 old_version, new_version, reason, metadata)
            VALUES
                ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            """,
            (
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

    async def create_round_score_event(
        self, round_id: str, actor_account_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return await self.db.commit(
            """
            INSERT INTO round_score_events (round_id, actor_account_id, event_type, payload)
            VALUES ($1,$2,'score_update',$3)
            RETURNING *
            """,
            (round_id, actor_account_id, json.dumps(payload)),
        )

    async def get_round_score_events(
        self, round_id: str, since_seq: int = 0, limit: int = 200
    ) -> List[Dict[str, Any]]:
        limit = min(max(int(limit), 1), 1000)
        return await self.db.select(
            """
            SELECT id, round_id, actor_account_id, event_type, sequence, payload, created_at
            FROM round_score_events
            WHERE round_id = $1 AND sequence > $2
            ORDER BY sequence ASC
            LIMIT $3
            """,
            (round_id, since_seq, limit),
        )

    async def get_game_format(self, name: str) -> Optional[Dict[str, Any]]:
        query = "SELECT id FROM game_formats WHERE lower(name) = lower($1) LIMIT 1"
        res = await self.db.select(query, (name,))
        if res:
             return res[0]
        return None
    
    async def get_game_format_fuzzy(self, name_norm: str) -> Optional[Dict[str, Any]]:
         query = "SELECT id FROM game_formats WHERE lower(name) = replace($1, '_', ' ') LIMIT 1"
         res = await self.db.select(query, (name_norm,))
         if res:
             return res[0]
         return None

    async def get_default_game_format(self) -> Optional[Dict[str, Any]]:
        """
        Resolve a default active game format.
        Prefer "Stroke Play" when present, otherwise any active format.
        """
        preferred = await self.db.select(
            """
            SELECT id
            FROM game_formats
            WHERE is_active = true AND lower(name) = 'stroke play'
            LIMIT 1
            """
        )
        if preferred:
            return preferred[0]

        fallback = await self.db.select(
            """
            SELECT id
            FROM game_formats
            WHERE is_active = true
            ORDER BY created_at ASC
            LIMIT 1
            """
        )
        if fallback:
            return fallback[0]
        return None

    async def find_matching_scorecard(self, hole_type: str, hole_count: int) -> Optional[str]:
        query = """
            SELECT id 
            FROM scorecards 
            WHERE hole_type = $1 
            AND hole_count = $2 
            AND is_active = true
            ORDER BY is_default DESC, created_at DESC
            LIMIT 1
        """
        res = await self.db.select(query, (hole_type, hole_count))
        if res:
            return res[0]["id"]
        return None

    async def get_active_round_chat(self, round_id: str) -> Optional[str]:
        query = """
            SELECT id FROM conversations 
            WHERE type = 'round' AND type_id = $1 AND is_active = true
        """
        res = await self.db.select(query, (round_id,))
        if res:
            return res[0]["id"]
        return None

    async def is_participant_in_conversation(self, conversation_id: str, user_id: str) -> bool:
        query = """
            SELECT 1 FROM conversation_participants 
            WHERE conversation_id = $1 AND user_id = $2 AND is_active = true
        """
        res = await self.db.select(query, (conversation_id, user_id))
        return bool(res)
    
    async def add_conversation_participant(self, data: Dict[str, Any]):
        return await self._insert("conversation_participants", data)

    async def get_creator_name(self, account_id: str) -> str:
        res = await self.db.select(
            "SELECT first_name, last_name FROM accounts WHERE id = $1", 
            (account_id,)
        )
        if res:
            return f"{res[0]['first_name']} {res[0]['last_name']}".strip()
        return "Unknown"

    async def get_game_format_by_id(self, format_id: str) -> Optional[Dict[str, Any]]:
        """Fetch game format by ID."""
        query = "SELECT * FROM game_formats WHERE id = $1"
        res = await self.db.select(query, (format_id,))
        return dict(res[0]) if res else None

    async def get_account_minimal(self, account_id: str) -> Optional[Dict[str, Any]]:
        """Fetch minimal account info for nesting."""
        query = """
            SELECT id, email, username, first_name, last_name, account_type, is_active, is_verified 
            FROM accounts 
            WHERE id = $1
        """
        res = await self.db.select(query, (account_id,))
        return dict(res[0]) if res else None

    async def update_golfer_handicap(self, account_id: str, handicap: float):
        query = """
            UPDATE golfers
            SET handicap = $1, updated_at = NOW()
            WHERE account_id = $2
        """
        await self.db.commit(query, (handicap, account_id))

    async def get_pending_payment(self, round_id: str, account_id: str) -> Optional[Dict[str, Any]]:
        """
        Get pending payment for a round and account.
        """
        query = """
            SELECT id, reference, status, amount, qr_code, metadata
            FROM payments
            WHERE metadata @> $1::jsonb
                AND status IN ('pending', 'processing')
            ORDER BY created_at DESC
            LIMIT 1
        """
        metadata_filter = json.dumps({"round_id": str(round_id), "account_id": str(account_id)})
        
        result = await self.db.select(query, (metadata_filter,))
        if result:
            return dict(result[0])
        return None

    async def get_tee_box_id_by_name_or_color(self, value: str) -> Optional[str]:
        """
        Look up a tee box ID by its name or color.
        """
        query = """
            SELECT id FROM tee_boxes 
            WHERE (LOWER(name) = LOWER($1) OR LOWER(color) = LOWER($1)) 
            AND is_active = true 
            ORDER BY is_default DESC, created_at ASC 
            LIMIT 1
        """
        res = await self.db.select(query, (value,))
        return str(res[0]["id"]) if res else None
