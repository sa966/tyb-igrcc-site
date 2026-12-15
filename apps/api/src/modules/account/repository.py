from datetime import datetime, date
from typing import Any, Dict, List, Optional

from src import Database
from src.core.manager import BaseManager
from oguild.response import Error

from src.modules.membership.active import active_membership_sql, club_today


class AccountRepository(BaseManager):
    def __init__(self, db: Database):
        super().__init__(db)

    async def get_membership_history_count(self, filters: Dict[str, Any], where_clause: str, params: List[Any]) -> int:
        count_query = f"""
            SELECT COUNT(*) AS total
            FROM account_memberships am
            INNER JOIN membership_plans mp ON am.membership_plan_id = mp.id
            WHERE {where_clause}
        """
        count_result = await self.db.select(count_query, tuple(params))
        return count_result[0]["total"] if count_result else 0

    async def get_membership_history(self, where_clause: str, params: List[Any], limit_param: int, offset_param: int) -> List[Dict[str, Any]]:
        membership_query = f"""
            SELECT 
                am.id,
                am.membership_number,
                am.status,
                am.start_date,
                am.end_date,
                am.renewal_date,
                am.auto_renewal,
                am.form_url,
                am.created_at as joined_date,
                am.updated_at,
                mp.id as plan_id,
                mp.membership_type,
                mp.plan_name,
                mp.duration_months,
                mp.description,
                mp.base_price,
                mp.discount_percentage,
                mp.final_price,
                mp.benefits,
                mp.restrictions
            FROM account_memberships am
            INNER JOIN membership_plans mp ON am.membership_plan_id = mp.id
            WHERE {where_clause}
            ORDER BY am.start_date DESC, am.created_at DESC
            LIMIT ${limit_param} OFFSET ${offset_param}
        """
        result = await self.db.select(membership_query, tuple(params))
        return [dict(row) for row in result]

    async def get_active_membership_details(self, account_id: str) -> Optional[Dict[str, Any]]:
        """Membership active today (Lagos) per the shared rule in
        src/modules/membership/active.py."""
        try:
            membership_query = f"""
                SELECT 
                    am.id,
                    am.membership_number,
                    am.status,
                    am.start_date,
                    am.end_date,
                    am.renewal_date,
                    am.auto_renewal,
                    am.created_at as joined_date,
                    am.updated_at,
                    mp.id as plan_id,
                    mp.membership_type,
                    mp.plan_name,
                    mp.duration_months,
                    mp.description,
                    mp.base_price,
                    mp.discount_percentage,
                    mp.final_price,
                    mp.benefits,
                    mp.restrictions
                FROM account_memberships am
                INNER JOIN membership_plans mp ON am.membership_plan_id = mp.id
                WHERE am.account_id = $1
                    AND {active_membership_sql('am', '$2')}
                ORDER BY am.end_date DESC, am.created_at DESC
                LIMIT 1
            """
            result = await self.db.select(
                membership_query, (account_id, club_today())
            )
            return dict(result[0]) if result else None
        except Exception:
            return None

    async def get_latest_membership_details(self, account_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the latest membership entry regardless of status.
        """
        try:
            membership_query = f"""
                SELECT 
                    am.id,
                    am.membership_number,
                    am.status,
                    ({active_membership_sql("am", "$2")}) AS is_current,
                    am.start_date,
                    am.end_date,
                    am.renewal_date,
                    am.auto_renewal,
                    am.created_at as joined_date,
                    am.updated_at,
                    mp.id as plan_id,
                    mp.membership_type,
                    mp.plan_name,
                    mp.duration_months,
                    mp.description,
                    mp.base_price,
                    mp.discount_percentage,
                    mp.final_price,
                    mp.benefits,
                    mp.restrictions
                FROM account_memberships am
                INNER JOIN membership_plans mp ON am.membership_plan_id = mp.id
                WHERE am.account_id = $1 
                -- The row in force today wins (a booked renewal for next
                -- year or an unpaid checkout must not hide it); otherwise
                -- the latest non-pending row, then anything.
                ORDER BY
                    CASE
                        WHEN {active_membership_sql("am", "$2")} THEN 0
                        WHEN LOWER(COALESCE(am.status, '')) = 'pending' THEN 2
                        ELSE 1
                    END,
                    am.start_date DESC, am.created_at DESC
                LIMIT 1
            """
            result = await self.db.select(membership_query, (account_id, club_today()))
            return dict(result[0]) if result else None
        except Exception:
            return None

    async def get_account_basic_info(self, account_id: str) -> Optional[Dict[str, Any]]:
        account_query = """
            SELECT 
                a.id,
                a.first_name,
                a.last_name,
                a.gender,
                a.date_of_birth,
                a.profile_image_url,
                a.email,
                a.phone_number,
                a.username,
                a.account_type,
                a.address,
                a.is_active,
                a.is_verified,
                a.is_guest,
                a.tybid,
                a.membership_number,
                a.public_id,
                a.created_at,
                a.updated_at,
                COALESCE(g.handicap, 0.0) as handicap,
                COALESCE(g.playing_hcp, 0.0) as playing_hcp,
                g.id as golfer_id,
                g.club_id,
                c.name as club_name,
                (
                    SELECT jsonb_object_agg(EXTRACT(YEAR FROM status_date)::text, status_val)
                    FROM (
                        SELECT 
                            DISTINCT ON (EXTRACT(YEAR FROM am_hist.start_date))
                            am_hist.start_date as status_date,
                            am_hist.status as status_val
                        FROM account_memberships am_hist
                        WHERE am_hist.account_id = a.id
                        AND am_hist.start_date IS NOT NULL
                        ORDER BY EXTRACT(YEAR FROM am_hist.start_date) DESC, am_hist.created_at DESC
                    ) year_statuses
                ) as membership_status_history
            FROM accounts a
            LEFT JOIN golfers g ON a.id = g.account_id
            LEFT JOIN clubs c ON g.club_id = c.id
            WHERE a.id = $1
        """
        result = await self.db.select(account_query, (account_id,))
        return dict(result[0]) if result else None

    async def get_total_rounds_count(self, account_id: str) -> int:
        # Completed rounds with scores: the same definition as
        # account_statistics.total_rounds, so Home, Profile and Stats agree.
        rounds_query = """
            SELECT COUNT(DISTINCT r.id) as total_rounds
            FROM rounds r
            JOIN round_scores rs ON rs.round_id = r.id
            WHERE rs.account_id = $1 AND r.is_complete = true
        """
        rounds_result = await self.db.select(rounds_query, (account_id,))
        return rounds_result[0]["total_rounds"] if rounds_result else 0

    async def get_total_connections_count(self, account_id: str) -> int:
        connections_query = """
            SELECT COUNT(*) as total_connections
            FROM account_connections
            WHERE (account_id = $1 OR friend_id = $1) AND status = 'accepted'
        """
        connections_result = await self.db.select(connections_query, (account_id,))
        return connections_result[0]["total_connections"] if connections_result else 0

    async def get_account_statistics(self, account_id: str) -> Optional[Dict[str, Any]]:
        try:
            stats_query = """
                SELECT * FROM account_statistics WHERE account_id = $1
            """
            result = await self.db.select(stats_query, (account_id,))
            return dict(result[0]) if result else None
        except Exception as e:
            # logger.warning(f"Failed to get account statistics: {e}")
            return None

    async def get_connections(self, account_id: str) -> List[Dict[str, Any]]:
        connections_query = """
            SELECT 
                ac.id,
                CASE 
                    WHEN ac.account_id = $1 THEN ac.friend_id 
                    ELSE ac.account_id 
                END as friend_id,
                ac.status,
                a.first_name,
                a.last_name,
                a.profile_image_url,
                a.username,
                a.tybid,
                g.handicap,
                g.playing_hcp
            FROM account_connections ac
            JOIN accounts a ON (
                (ac.account_id = $1 AND ac.friend_id = a.id) OR 
                (ac.friend_id = $1 AND ac.account_id = a.id)
            )
            LEFT JOIN golfers g ON a.id = g.account_id
            WHERE (ac.account_id = $1 OR ac.friend_id = $1) AND ac.status = 'accepted'
        """
        result = await self.db.select(connections_query, (account_id,))
        return [dict(row) for row in result]

    async def check_account_exists(self, account_id: str) -> bool:
        return await self.record_exists("accounts", account_id)

    async def check_connection_exists(self, account_id: str, friend_id: str) -> Optional[Dict[str, Any]]:
        result = await self.get_data("account_connections", filters={"account_id": account_id, "friend_id": friend_id})
        if result and result.get("data"):
            return result["data"][0]
        return None

    async def create_connection_request(self, account_id: str, friend_id: str) -> Dict[str, Any]:
        connection_data = {
            "account_id": account_id,
            "friend_id": friend_id,
            "status": "pending",
        }
        return await self.create_data("account_connections", connection_data)

    async def get_account_name(self, account_id: str) -> Optional[str]:
        query = "SELECT first_name, last_name FROM accounts WHERE id = $1"
        result = await self.db.select(query, (account_id,))
        if result:
            return f"{result[0]['first_name']} {result[0]['last_name']}".strip()
        return None

    async def get_pending_connection_requests(self, account_id: str) -> List[Dict[str, Any]]:
        requests_query = """
            SELECT 
                ac.id,
                ac.account_id,
                ac.friend_id,
                ac.status,
                ac.created_at,
                a.first_name,
                a.last_name,
                a.profile_image_url,
                a.username,
                a.tybid,
                g.handicap,
                g.playing_hcp
            FROM account_connections ac
            JOIN accounts a ON ac.account_id = a.id
            LEFT JOIN golfers g ON a.id = g.account_id
            WHERE ac.friend_id = $1 AND ac.status = 'pending'
        """
        result = await self.db.select(requests_query, (account_id,))
        return [dict(row) for row in result]

    async def get_connection_by_id(self, connection_id: str) -> Optional[Dict[str, Any]]:
        return await self.get_data("account_connections", filters={"id": connection_id})

    async def update_connection_status(self, connection_id: str, status: str) -> None:
        await self.update_data("account_connections", connection_id, {"status": status})

    async def delete_connection(self, connection_id: str) -> None:
        await self.delete_data("account_connections", [connection_id])

    async def find_connection_by_users(self, user1_id: str, user2_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT id FROM account_connections 
            WHERE (account_id = $1 AND friend_id = $2) 
            OR (account_id = $2 AND friend_id = $1)
        """
        result = await self.db.select(query, (user1_id, user2_id))
        return dict(result[0]) if result else None

    async def get_golfer_id(self, account_id: str) -> Optional[str]:
        query = "SELECT id FROM golfers WHERE account_id = $1"
        result = await self.db.select(query, (account_id,))
        return result[0]["id"] if result else None

    async def get_my_rounds(self, account_id: str) -> List[Dict[str, Any]]:
        rounds_query = """
            SELECT 
                r.id,
                r.name,
                r.type,
                r.game_format_id,
                r.code,
                r.hole_type,
                r.hole_count,
                r.starting_hole,
                r.start_date,
                r.start_time,
                r.end_date,
                r.notes,
                r.is_complete,
                r.settings,
                r.created_at,
                r.updated_at
            FROM rounds r
            JOIN round_participants rp ON r.id = rp.round_id
            WHERE rp.account_id = $1
            ORDER BY r.created_at DESC
        """
        result = await self.db.select(rounds_query, (account_id,))
        return [dict(row) for row in result]

    async def get_my_equipment(self, account_id: str) -> List[Dict[str, Any]]:
        result = await self.get_data(
            "equipment",
            filters={"account_id": account_id, "is_active": True},
        )
        return result.get("data", []) if result else []

    async def add_equipment(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.create_data("equipment", data)

    async def get_my_bookings(self, account_id: str) -> List[Dict[str, Any]]:
        bookings_query = """
            SELECT 
                b.id,
                b.booking_reference,
                b.booking_date,
                b.players_count,
                b.total_price,
                b.price_per_player,
                b.booking_status,
                b.special_requests,
                b.created_at,
                b.updated_at,
                t.tee_date,
                t.tee_time,
                t.name,
                t.category,
                t.time_slot,
                t.duration_minutes,
                t.max_players,
                t.member_base_price,
                t.non_member_base_price,
                t.discount_percentage,
                t.is_cancelled,
                t.is_system_generated,
                t.is_manual_override
            FROM tee_time_bookings b
            JOIN tee_times t ON b.tee_time_id = t.id
            WHERE b.account_id = $1
            ORDER BY b.created_at DESC
        """
        result = await self.db.select(bookings_query, (account_id,))
        return [dict(row) for row in result]

    async def get_account_gallery(self, where_clause: str, params: List[Any], limit_param: int, offset_param: int) -> List[Dict[str, Any]]:
        data_query = f"""
            SELECT 
                ag.id,
                ag.account_id,
                ag.media_id,
                ag.album_name,
                ag.is_public,
                ag.is_active,
                ag.created_at,
                ag.updated_at,
                m.file_name,
                m.file_url,
                m.alt_text,
                m.caption,
                m.media_type,
                m.uploaded_by,
                m.storage_provider,
                m.mime_type,
                m.thumbnail_url,
                m.file_size_bytes,
                m.file_format
            FROM account_gallery ag
            LEFT JOIN media m ON ag.media_id = m.id
            WHERE {where_clause}
            ORDER BY ag.created_at DESC
            LIMIT ${limit_param} OFFSET ${offset_param}
        """
        result = await self.db.select(data_query, tuple(params))
        return [dict(row) for row in result]

    async def get_account_gallery_count(self, where_clause: str, params: List[Any]) -> int:
        count_query = f"""
            SELECT COUNT(*) AS total
            FROM account_gallery ag
            JOIN media m ON ag.media_id = m.id
            WHERE {where_clause}
        """
        count_result = await self.db.select(count_query, tuple(params))
        return count_result[0]["total"] if count_result else 0

    async def get_gallery_image(self, account_id: str, media_id: str) -> Optional[Dict[str, Any]]:
        gallery_query = """
            SELECT ag.id, m.file_url
            FROM account_gallery ag
            JOIN media m ON ag.media_id = m.id
            WHERE ag.account_id = $1 AND ag.media_id = $2 AND ag.is_active = true
        """
        result = await self.db.select(gallery_query, (account_id, media_id))
        return dict(result[0]) if result else None
    
    async def get_accounts_with_membership_count(self, where_clause: str, params: List[Any], date_param: int) -> int:
        count_query = f"""
            SELECT COUNT(DISTINCT a.id) AS total
            FROM accounts a
            LEFT JOIN golfers g ON g.account_id = a.id
            LEFT JOIN LATERAL (
                SELECT 
                    am2.status,
                    am2.membership_number,
                    am2.start_date,
                    am2.end_date,
                    am2.membership_plan_id as plan_id,
                    mp.membership_type
                FROM account_memberships am2
                INNER JOIN membership_plans mp ON am2.membership_plan_id = mp.id
                WHERE am2.account_id = a.id
                    -- An unpaid checkout isn't a membership.
                    AND LOWER(COALESCE(am2.status, '')) <> 'pending'
                    AND (
                        (am2.status = 'active' AND am2.start_date <= ${date_param} AND (am2.end_date IS NULL OR am2.end_date >= ${date_param}))
                        OR true
                    )
                ORDER BY 
                    (am2.status = 'active' AND am2.start_date <= ${date_param} AND (am2.end_date IS NULL OR am2.end_date >= ${date_param})) DESC,
                    (am2.status = 'active') DESC,
                    am2.created_at DESC
                LIMIT 1
            ) am ON true
            WHERE {where_clause}
        """
        count_result = await self.db.select(count_query, tuple(params))
        return count_result[0]["total"] if count_result else 0

    async def get_accounts_with_membership(self, where_clause: str, params: List[Any], limit_param: int, offset_param: int, date_param: int, order_by: str = "a.created_at DESC") -> List[Dict[str, Any]]:
        data_query = f"""
            SELECT 
                a.id,
                a.first_name,
                a.last_name,
                a.email,
                a.username,
                a.profile_image_url,
                a.account_type,
                a.is_active,
                a.is_verified,
                a.is_guest,
                a.title,
                a.created_at,
                a.updated_at,
                a.phone_number,
                a.tybid,
                COALESCE(g.handicap, 0.0) AS handicap,
                COALESCE(g.playing_hcp, 0.0) AS playing_hcp,
                g.club_id,
                -- Get aggregated membership history by year
                (
                    SELECT jsonb_object_agg(EXTRACT(YEAR FROM status_date)::text, status_val)
                    FROM (
                        SELECT 
                            DISTINCT ON (EXTRACT(YEAR FROM am_hist.start_date))
                            am_hist.start_date as status_date,
                            am_hist.status as status_val
                        FROM account_memberships am_hist
                        WHERE am_hist.account_id = a.id
                        AND am_hist.start_date IS NOT NULL
                        ORDER BY EXTRACT(YEAR FROM am_hist.start_date) DESC, am_hist.created_at DESC
                    ) year_statuses
                ) as membership_status_history,
                -- Get current active or most relevant membership based on date filter or today
                am.membership_id,
                am.membership_number,
                -- If we have a specific year filter, we should try to get status from that year, 
                -- otherwise revert to the joined LATERAL result
                COALESCE(
                    (
                        SELECT am_filter.status 
                        FROM account_memberships am_filter 
                        WHERE am_filter.account_id = a.id 
                        AND am_filter.start_date <= ${date_param} 
                        AND (am_filter.end_date IS NULL OR am_filter.end_date >= ${date_param})
                        ORDER BY am_filter.created_at DESC
                        LIMIT 1
                    ),
                    am.status
                ) as membership_status,
                am.start_date as membership_start_date,
                am.end_date as membership_end_date,
                am.renewal_date as membership_renewal_date,
                am.auto_renewal as membership_auto_renewal,
                am.joined_date as membership_joined_date,
                am.updated_at as membership_updated_at,
                am.plan_id as membership_plan_id,
                am.plan_name as membership_plan_name,
                am.membership_type as membership_plan_type,
                am.duration_months as membership_duration_months,
                am.base_price as membership_base_price,
                am.discount_percentage as membership_discount_percentage,
                am.final_price as membership_final_price,
                am.benefits as membership_benefits,
                am.restrictions as membership_restrictions
            FROM accounts a
            LEFT JOIN golfers g ON g.account_id = a.id
            LEFT JOIN LATERAL (
                SELECT 
                    am2.id as membership_id,
                    am2.membership_number,
                    am2.status,
                    am2.start_date,
                    am2.end_date,
                    am2.renewal_date,
                    am2.auto_renewal,
                    am2.created_at as joined_date,
                    am2.updated_at,
                    mp.id as plan_id,
                    mp.plan_name,
                    mp.membership_type,
                    mp.duration_months,
                    mp.base_price,
                    mp.discount_percentage,
                    mp.final_price,
                    mp.benefits,
                    mp.restrictions
                FROM account_memberships am2
                INNER JOIN membership_plans mp ON am2.membership_plan_id = mp.id
                WHERE am2.account_id = a.id
                    -- An unpaid checkout isn't a membership.
                    AND LOWER(COALESCE(am2.status, '')) <> 'pending'
                    -- We fetch the "best" membership to show detail for (Active > New > Paid > Others)
                    -- Prioritize active ones covering the requested date
                    AND (
                        (am2.status = 'active' AND am2.start_date <= ${date_param} AND (am2.end_date IS NULL OR am2.end_date >= ${date_param}))
                        OR
                        -- Fallback to any membership if no active one found for date, order by creation
                         true
                    )
                ORDER BY 
                    -- Priority: Active covering date > Any Active > Most recently created
                    (am2.status = 'active' AND am2.start_date <= ${date_param} AND (am2.end_date IS NULL OR am2.end_date >= ${date_param})) DESC,
                    (am2.status = 'active') DESC,
                    am2.created_at DESC
                LIMIT 1
            ) am ON true
            WHERE {where_clause}
            ORDER BY {order_by}, a.id
            LIMIT ${limit_param} OFFSET ${offset_param}
        """
        result = await self.db.select(data_query, tuple(params))
        return [dict(row) for row in result]

    async def update_account(self, account_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.update_data("accounts", account_id, data)

    async def create_account(self, data: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.create_data("accounts", data)
        if isinstance(result, list):
            return result[0]
        return result

    async def update_golfer(self, golfer_id: str, data: Dict[str, Any]) -> None:
        await self.update_data("golfers", golfer_id, data)

    async def create_golfer(self, data: Dict[str, Any]) -> None:
        await self.create_data("golfers", data)

    async def get_golfer_id_by_account(self, account_id: str) -> Optional[str]:
        return await self.get_golfer_id(account_id)

    async def get_round_invites(self, account_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                rp.id,
                rp.round_id,
                rp.status,
                rp.green_fee_amount,
                rp.created_at,
                r.name,
                r.start_date,
                r.start_time,
                r.hole_type,
                r.game_format_id,
                a.first_name as creator_first_name,
                a.last_name as creator_last_name
            FROM round_participants rp
            JOIN rounds r ON rp.round_id = r.id
            JOIN accounts a ON r.created_by = a.id
            WHERE rp.account_id = $1 AND rp.status = 'invited'
        """
        result = await self.db.select(query, (account_id,))
        return [dict(row) for row in result]

    async def get_user_notifications(self, user_id: str, limit: int, offset: int, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        conditions = ["user_id = $1"]
        params = [user_id]
        param_idx = 2
        
        if filters.get("is_read") is not None:
             conditions.append(f"is_read = ${param_idx}")
             params.append(filters["is_read"])
             param_idx += 1
             
        if filters.get("type"):
             conditions.append(f"type = ${param_idx}")
             params.append(filters["type"])
             param_idx += 1
             
        where_clause = " AND ".join(conditions)
        
        query = f"""
            SELECT * FROM notifications 
            WHERE {where_clause}
            ORDER BY created_at DESC
            LIMIT ${param_idx} OFFSET ${param_idx + 1}
        """
        params.extend([limit, offset])
        
        result = await self.db.select(query, tuple(params))
        return [dict(row) for row in result]

    async def get_total_notifications_count(self, user_id: str, filters: Dict[str, Any]) -> int:
        conditions = ["user_id = $1"]
        params = [user_id]
        param_idx = 2
        
        if filters.get("is_read") is not None:
             conditions.append(f"is_read = ${param_idx}")
             params.append(filters["is_read"])
             param_idx += 1
             
        if filters.get("type"):
             conditions.append(f"type = ${param_idx}")
             params.append(filters["type"])
             param_idx += 1
             
        where_clause = " AND ".join(conditions)
        
        query = f"SELECT COUNT(*) as total FROM notifications WHERE {where_clause}"
        result = await self.db.select(query, tuple(params))
        return result[0]["total"] if result else 0

    async def get_unread_notification_count(self, user_id: str) -> int:
        query = "SELECT COUNT(*) as total FROM notifications WHERE user_id = $1 AND is_read = false"
        result = await self.db.select(query, (user_id,))
        return result[0]["total"] if result else 0

    async def mark_notification_read(self, notification_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        query = """
            UPDATE notifications
            SET is_read = true, read_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND user_id = $2
            RETURNING *
        """
        result = await self.db.select(query, (notification_id, user_id))
        return dict(result[0]) if result else None

    async def deactivate_device_tokens_of_other_accounts(
        self, account_id: str, installation_id: str, push_token: str
    ) -> int:
        """A device (installation / push token) belongs to whoever registered
        it last: stop pushing to any other account still bound to it, so a
        shared phone no longer receives the previous user's notifications."""
        rows = await self.db.select(
            """
            UPDATE device_tokens
            SET is_active = false,
                invalidated_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_id <> $1
              AND is_active = true
              AND (installation_id = $2 OR push_token = $3)
            RETURNING id
            """,
            (account_id, installation_id, push_token),
        )
        return len(rows) if rows else 0

    async def upsert_device_token(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        query = """
            INSERT INTO device_tokens (
                account_id,
                session_id,
                installation_id,
                push_token,
                platform,
                provider,
                token_type,
                app_version,
                build_version,
                device_name,
                device_model,
                os_name,
                os_version,
                manufacturer,
                is_physical_device
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
            ON CONFLICT (account_id, installation_id, token_type)
            DO UPDATE SET
                session_id = EXCLUDED.session_id,
                push_token = EXCLUDED.push_token,
                platform = EXCLUDED.platform,
                provider = EXCLUDED.provider,
                app_version = EXCLUDED.app_version,
                build_version = EXCLUDED.build_version,
                device_name = EXCLUDED.device_name,
                device_model = EXCLUDED.device_model,
                os_name = EXCLUDED.os_name,
                os_version = EXCLUDED.os_version,
                manufacturer = EXCLUDED.manufacturer,
                is_physical_device = EXCLUDED.is_physical_device,
                is_active = true,
                last_used_at = CURRENT_TIMESTAMP,
                invalidated_at = NULL,
                updated_at = CURRENT_TIMESTAMP
            RETURNING *
        """
        result = await self.db.commit(
            query,
            (
                payload["account_id"],
                payload.get("session_id"),
                payload["installation_id"],
                payload["push_token"],
                payload["platform"],
                payload.get("provider"),
                payload.get("token_type", "push"),
                payload.get("app_version"),
                payload.get("build_version"),
                payload.get("device_name"),
                payload.get("device_model"),
                payload.get("os_name"),
                payload.get("os_version"),
                payload.get("manufacturer"),
                payload.get("is_physical_device", True),
            ),
        )
        return result if isinstance(result, dict) else {}

    async def deactivate_device_token(
        self,
        account_id: str,
        session_id: str,
        installation_id: str,
        token_type: str = "push",
        push_token: Optional[str] = None,
    ) -> int:
        query = """
            UPDATE device_tokens
            SET is_active = false,
                invalidated_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_id = $1
              AND session_id = $2
              AND installation_id = $3
              AND token_type = $4
        """
        params: List[Any] = [account_id, session_id, installation_id, token_type]
        if push_token:
            query += " AND push_token = $5"
            params.append(push_token)
        query += " RETURNING id"

        rows = await self.db.select(query, tuple(params))
        return len(rows or [])

    async def get_account_by_tybid(self, tybid: str) -> Optional[Dict[str, Any]]:
        from src.modules.authentication.identity import tybid_from_membership_no

        result = await self.get_data("accounts", filters={"tybid": tybid_from_membership_no(tybid)})
        if result and isinstance(result, dict) and "data" in result and result["data"]:
            return result["data"][0]
        return None

    async def delete_account(self, account_id: str) -> None:
        await self.db.commit("DELETE FROM accounts WHERE id = $1", (account_id,))
    

    # ---- Self-service profile edits -------------------------------------

    async def username_taken(self, username: str, exclude_account_id: str) -> bool:
        rows = await self.db.select(
            "SELECT 1 FROM accounts WHERE LOWER(username) = LOWER($1) AND id <> $2 LIMIT 1",
            (username, str(exclude_account_id)),
        )
        return bool(rows)

    async def get_golfer_handicap(self, account_id: str) -> Optional[float]:
        rows = await self.db.select(
            "SELECT handicap FROM golfers WHERE account_id = $1", (str(account_id),)
        )
        if not rows or rows[0].get("handicap") is None:
            return None
        return float(rows[0]["handicap"])

    # ---- Handicap change requests ----------------------------------------

    _HANDICAP_REQUEST_COLUMNS = """
        hcr.id, hcr.account_id, hcr.current_handicap, hcr.requested_handicap,
        hcr.reason, hcr.status, hcr.reviewed_by, hcr.reviewed_at,
        hcr.review_note, hcr.created_at, hcr.updated_at
    """

    async def get_pending_handicap_request(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT {self._HANDICAP_REQUEST_COLUMNS}
            FROM handicap_change_requests hcr
            WHERE hcr.account_id = $1 AND hcr.status = 'pending'
            LIMIT 1
            """,
            (str(account_id),),
        )
        return dict(rows[0]) if rows else None

    async def create_handicap_request(self, data: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.create_data("handicap_change_requests", data)
        if isinstance(result, list):
            return result[0]
        return result

    async def list_my_handicap_requests(self, account_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT {self._HANDICAP_REQUEST_COLUMNS}
            FROM handicap_change_requests hcr
            WHERE hcr.account_id = $1
            ORDER BY hcr.created_at DESC
            LIMIT $2
            """,
            (str(account_id), limit),
        )
        return [dict(r) for r in rows]

    async def list_handicap_requests(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        params: List[Any] = []
        where = ""
        if status:
            where = "WHERE hcr.status = $1"
            params.append(status)
        rows = await self.db.select(
            f"""
            SELECT {self._HANDICAP_REQUEST_COLUMNS},
                   a.first_name, a.last_name, a.username, a.email,
                   a.profile_image_url, a.tybid,
                   g.handicap AS live_handicap
            FROM handicap_change_requests hcr
            JOIN accounts a ON a.id = hcr.account_id
            LEFT JOIN golfers g ON g.account_id = hcr.account_id
            {where}
            ORDER BY
              CASE WHEN hcr.status = 'pending' THEN 0 ELSE 1 END,
              hcr.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return [dict(r) for r in rows]

    async def get_handicap_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT {self._HANDICAP_REQUEST_COLUMNS}
            FROM handicap_change_requests hcr
            WHERE hcr.id = $1
            """,
            (str(request_id),),
        )
        return dict(rows[0]) if rows else None

    async def review_handicap_request(
        self, request_id: str, status: str, reviewer_id: str, note: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        """Only a still-pending request can be reviewed; returns None otherwise."""
        rows = await self.db.select(
            f"""
            UPDATE handicap_change_requests hcr
            SET status = $2, reviewed_by = $3, reviewed_at = NOW(),
                review_note = $4, updated_at = NOW()
            WHERE hcr.id = $1 AND hcr.status = 'pending'
            RETURNING {self._HANDICAP_REQUEST_COLUMNS}
            """,
            (str(request_id), status, str(reviewer_id), note),
        )
        return dict(rows[0]) if rows else None
