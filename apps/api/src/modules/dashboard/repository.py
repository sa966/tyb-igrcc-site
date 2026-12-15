from datetime import datetime, timedelta, date
from typing import Any, Dict, Optional, Sequence

from src import Database
from src.core.manager import BaseManager


class DashboardRepository(BaseManager):
    """
    Handles database interactions for the admin dashboard.
    """

    def __init__(self, db: Database):
        super().__init__(db)

    async def fetch_single_row(self, view_name: str) -> Optional[Dict[str, Any]]:
        if view_name not in self.ALLOWED_DASHBOARD_VIEWS:
            raise ValueError("Invalid dashboard view requested")
        rows = await self.db.select(f"SELECT * FROM {view_name}")
        return rows[0] if rows else None

    async def fetch_overview(self) -> Dict[str, Any]:
        return await self.fetch_single_row("dashboard_overview_metrics") or {}

    async def fetch_membership_summary(
        self, membership_limit: Optional[int]
    ) -> Sequence[Dict[str, Any]]:
        query = """
            SELECT *
            FROM dashboard_membership_summary
            ORDER BY plan_name ASC
        """
        results = await self.db.select(query)
        if membership_limit:
            return results[:membership_limit]
        return results

    async def fetch_payment_summary(
        self, payment_days: Optional[int], payment_limit: Optional[int]
    ) -> Sequence[Dict[str, Any]]:
        params = []
        clauses = []

        if payment_days:
            # Using datetime.utcnow() might be deprecated in newer python versions but keeping logic same
            start_date = datetime.utcnow().date() - timedelta(days=payment_days - 1)
            clauses.append("payment_date >= $1")
            params.append(start_date)

        where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order_clause = "ORDER BY payment_date DESC"

        query = f"""
            SELECT *
            FROM dashboard_payment_summary
            {where_clause}
            {order_clause}
        """

        results = await self.db.select(query, params if params else None)

        if payment_limit:
            return results[:payment_limit]
        return results

    async def fetch_revenue_analytics(
        self, revenue_months: Optional[int]
    ) -> Sequence[Dict[str, Any]]:
        query = """
            SELECT *
            FROM revenue_analytics
            ORDER BY revenue_month DESC
        """

        results = await self.db.select(query)

        if revenue_months:
            return results[:revenue_months]
        return results

    async def fetch_tee_time_utilization(
        self, tee_time_limit: Optional[int]
    ) -> Sequence[Dict[str, Any]]:
        query = """
            SELECT *
            FROM tee_time_utilization_analytics
            ORDER BY tee_date DESC, tee_hour ASC
        """

        results = await self.db.select(query)

        if tee_time_limit:
            return results[:tee_time_limit]
        return results

    async def fetch_player_performance(
        self, performance_limit: int
    ) -> Sequence[Dict[str, Any]]:
        query = """
            SELECT *
            FROM player_performance_analytics
            ORDER BY total_rounds DESC
            LIMIT $1
        """
        return await self.db.select(query, (performance_limit,))

    async def fetch_handicap_progression(
        self, handicap_limit: int
    ) -> Sequence[Dict[str, Any]]:
        query = """
            SELECT *
            FROM handicap_progression_analytics
            ORDER BY round_date DESC
            LIMIT $1
        """
        return await self.db.select(query, (handicap_limit,))

    async def fetch_active_tournaments(
        self, tournament_limit: int, include_status: bool = True
    ) -> Sequence[Dict[str, Any]]:
        query = """
            SELECT *
            FROM dashboard_active_tournaments t
            ORDER BY status_category ASC, start_date ASC, tournament_name ASC
            LIMIT $1
        """

        rows = await self.db.select(query, (tournament_limit,))

        if not include_status:
            for row in rows:
                row.pop("status_category", None)

        return rows

    async def fetch_active_rounds(
        self, round_limit: int, include_status: bool = True
    ) -> Sequence[Dict[str, Any]]:
        query = """
            SELECT *
            FROM dashboard_active_rounds r
            ORDER BY status_category ASC, start_date ASC, start_time ASC NULLS LAST, round_name ASC
            LIMIT $1
        """

        rows = await self.db.select(query, (round_limit,))

        if not include_status:
            for row in rows:
                row.pop("status_category", None)

        return rows

    async def fetch_round_leaderboards(
        self,
        leaderboard_top: int,
        leaderboard_round_limit: Optional[int],
        round_filter: Optional[str],
        tournament_filter: Optional[str],
    ) -> Sequence[Dict[str, Any]]:
        query = """
            WITH filtered_rounds AS (
                SELECT *
                FROM dashboard_active_rounds dar
                WHERE ($3::UUID IS NULL OR dar.round_id = $3::UUID)
                  AND ($4::UUID IS NULL OR dar.tournament_id = $4::UUID)
                ORDER BY
                    CASE
                        WHEN dar.status_category = 'active' THEN 0
                        WHEN dar.status_category = 'upcoming' THEN 1
                        ELSE 2
                    END,
                    dar.start_date DESC,
                    dar.start_time DESC NULLS LAST,
                    dar.round_name ASC
                LIMIT COALESCE($2::INT, 2147483647)
            )
            SELECT
                fr.round_id,
                fr.round_name,
                fr.round_type,
                fr.start_date,
                fr.start_time,
                fr.end_date,
                fr.hole_type,
                fr.hole_count,
                fr.is_complete,
                fr.created_by,
                fr.participant_count::integer,
                fr.active_participants::integer,
                fr.completed_participants::integer,
                fr.invited_participants::integer,
                fr.tournament_id,
                fr.tournament_name,
                fr.tournament_status,
                fr.status_category,
                COALESCE(lb.entries, '[]'::json) AS leaderboard
            FROM filtered_rounds fr
            LEFT JOIN LATERAL (
                SELECT json_agg(entry ORDER BY entry.position) AS entries
                FROM (
                    SELECT
                        ROW_NUMBER() OVER (
                            ORDER BY
                                agg.total_strokes ASC NULLS LAST,
                                agg.account_id
                        ) AS position,
                        agg.account_id,
                        agg.username,
                        agg.first_name,
                        agg.last_name,
                        agg.total_strokes,
                        CASE
                            WHEN agg.total_strokes IS NULL THEN NULL
                            ELSE agg.total_strokes - COALESCE(
                                (
                                    SELECT SUM(COALESCE(h.par, 4))
                                    FROM scorecard_holes sh
                                    JOIN holes h ON h.id = sh.hole_id
                                    WHERE sh.scorecard_id = agg.scorecard_id
                                ),
                                agg.hole_count * 4
                            )::INTEGER
                        END AS score_to_par,
                        agg.last_updated,
                        agg.tournament_id,
                        agg.tournament_name
                    FROM (
                        SELECT
                            rp.account_id,
                            a.username,
                            a.first_name,
                            a.last_name,
                            SUM(rs.strokes)::INTEGER AS total_strokes,
                            MAX(rs.updated_at) AS last_updated,
                            r.scorecard_id,
                            r.hole_count,
                            fr.tournament_id,
                            fr.tournament_name
                        FROM round_participants rp
                        JOIN rounds r ON r.id = rp.round_id
                        JOIN accounts a ON a.id = rp.account_id
                        LEFT JOIN round_scores rs
                            ON rs.round_id = rp.round_id
                           AND rs.account_id = rp.account_id
                        WHERE rp.round_id = fr.round_id
                          AND COALESCE(rp.status, '') <> 'declined'
                        GROUP BY
                            rp.account_id,
                            a.username,
                            a.first_name,
                            a.last_name,
                            r.scorecard_id,
                            r.hole_count,
                            fr.tournament_id,
                            fr.tournament_name
                    ) agg
                    ORDER BY
                        agg.total_strokes ASC NULLS LAST,
                        agg.account_id
                    LIMIT GREATEST($1::INT, 1)
                ) entry
            ) lb ON TRUE
        """

        return await self.db.select(
            query,
            (leaderboard_top, leaderboard_round_limit, round_filter, tournament_filter),
        )

    # App activity: sessions made by the mobile app (its HTTP clients:
    # okhttp on Android, "TYB/… CFNetwork" on iOS, Dart for the old app) plus
    # push-token registrations, which the app refreshes when opened. Web
    # admin sign-ins and test tools (curl, Postman) never count.
    _APP_ACTIVITY = """
WITH activity AS (
  SELECT s.account_id,
         coalesce(s.last_seen_at, s.created_at) AS seen_at,
         s.created_at AS first_at,
         nullif(s.app_version, '') AS app_version,
         CASE WHEN s.platform IN ('ios','android') THEN s.platform
              WHEN s.user_agent ILIKE 'okhttp%' THEN 'android'
              WHEN s.user_agent ILIKE 'TYB/%' OR s.user_agent ILIKE '%CFNetwork%' THEN 'ios' END AS os
  FROM sessions s
  WHERE s.platform IN ('mobile','ios','android')
     OR s.user_agent ILIKE 'okhttp%' OR s.user_agent ILIKE 'TYB/%'
     OR s.user_agent ILIKE '%CFNetwork%' OR s.user_agent ILIKE 'Dart/%'
  UNION ALL
  SELECT d.account_id, coalesce(d.last_used_at, d.updated_at, d.created_at), d.created_at, nullif(d.app_version, ''), lower(d.platform)
  FROM device_tokens d
),
per_account AS (
  SELECT a.account_id,
         max(a.seen_at) AS last_seen,
         min(a.first_at) AS first_seen,
         (array_agg(a.os ORDER BY a.seen_at DESC NULLS LAST) FILTER (WHERE a.os IS NOT NULL))[1] AS os,
         (array_agg(a.app_version ORDER BY a.seen_at DESC NULLS LAST) FILTER (WHERE a.app_version IS NOT NULL))[1] AS app_version
  FROM activity a JOIN accounts acc ON acc.id = a.account_id
  WHERE NOT coalesce(acc.is_guest, false)
  GROUP BY a.account_id
)
    """

    async def fetch_app_usage(self, start: date, end: date) -> Dict[str, Any]:
        """Who uses the app: totals, recent activity, platforms, versions,
        and new sign-ups / member activations per club day."""
        totals = await self.db.select(
            self._APP_ACTIVITY
            + """
            SELECT
                count(*)::INTEGER AS app_users,
                count(*) FILTER (WHERE last_seen >= now() - interval '7 days')::INTEGER AS active_7d,
                count(*) FILTER (WHERE last_seen >= now() - interval '30 days')::INTEGER AS active_30d,
                (SELECT count(*) FROM accounts WHERE membership_number IS NOT NULL AND is_active)::INTEGER AS members,
                (SELECT count(*) FROM per_account p JOIN accounts a ON a.id = p.account_id
                  WHERE a.membership_number IS NOT NULL AND a.is_active)::INTEGER AS members_on_app,
                (SELECT count(DISTINCT d.account_id) FROM device_tokens d JOIN accounts a ON a.id = d.account_id
                  WHERE d.is_active AND NOT coalesce(a.is_guest, false))::INTEGER AS push_reachable
            FROM per_account
            """,
        )
        platforms = await self.db.select(
            self._APP_ACTIVITY
            + """
            SELECT coalesce(os, 'unknown') AS platform, count(*)::INTEGER AS users
            FROM per_account WHERE last_seen >= now() - interval '30 days'
            GROUP BY 1 ORDER BY 2 DESC
            """,
        )
        versions = await self.db.select(
            self._APP_ACTIVITY
            + """
            SELECT coalesce(app_version, 'unknown') AS version, count(*)::INTEGER AS users
            FROM per_account WHERE last_seen >= now() - interval '30 days'
            GROUP BY 1 ORDER BY 2 DESC
            """,
        )
        # New app users = the day someone first used the app: the closest
        # thing to installs we can see (the stores don't report installs to us).
        daily = await self.db.select(
            self._APP_ACTIVITY
            + """,
            days AS (
                SELECT generate_series($1::date, $2::date, interval '1 day')::date AS day
            ),
            signups AS (
                SELECT (created_at AT TIME ZONE 'Africa/Lagos')::date AS day, count(*)::INTEGER AS n
                FROM accounts
                WHERE NOT coalesce(is_guest, false) AND account_type = 'golfer'
                  AND (created_at AT TIME ZONE 'Africa/Lagos')::date BETWEEN $1::date AND $2::date
                GROUP BY 1
            ),
            activations AS (
                SELECT (completed_at AT TIME ZONE 'Africa/Lagos')::date AS day, count(DISTINCT account_id)::INTEGER AS n
                FROM account_activations
                WHERE (completed_at AT TIME ZONE 'Africa/Lagos')::date BETWEEN $1::date AND $2::date
                GROUP BY 1
            )
            ,
            first_use AS (
                SELECT (first_seen AT TIME ZONE 'Africa/Lagos')::date AS day, count(*)::INTEGER AS n
                FROM per_account
                WHERE (first_seen AT TIME ZONE 'Africa/Lagos')::date BETWEEN $1::date AND $2::date
                GROUP BY 1
            )
            SELECT days.day, coalesce(signups.n, 0) AS signups, coalesce(activations.n, 0) AS activations,
                   coalesce(first_use.n, 0) AS new_app_users
            FROM days
            LEFT JOIN signups ON signups.day = days.day
            LEFT JOIN activations ON activations.day = days.day
            LEFT JOIN first_use ON first_use.day = days.day
            ORDER BY days.day
            """,
            (start, end),
        )
        return {
            "days": (end - start).days + 1,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "totals": dict(totals[0]) if totals else {},
            "platforms": [dict(r) for r in platforms or []],
            "versions": [dict(r) for r in versions or []],
            "daily": [dict(r) for r in daily or []],
        }

    ALLOWED_DASHBOARD_VIEWS = {
        "dashboard_overview_metrics",
        "dashboard_membership_summary",
        "dashboard_payment_summary",
        "revenue_analytics",
        "tee_time_utilization_analytics",
        "player_performance_analytics",
        "handicap_progression_analytics",
        "dashboard_active_tournaments",
        "dashboard_active_rounds",
    }
