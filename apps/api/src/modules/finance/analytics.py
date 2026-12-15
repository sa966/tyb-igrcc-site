"""Club-day analytics for receipts, the tee sheet, and recorded golf activity."""

from calendar import day_name
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from oguild.response import Error

from src.modules.membership.active import club_today

from .service import ALL_TIME_MAX_DAYS, COLLECTED, PAYMENTS_SQL, TZ, FinanceReport, _d, parse_filters

CONFIRMED = ("confirmed", "paid", "success")
PLAYABLE_BOOKINGS = """
    SELECT b.id, b.tee_time_id, b.account_id, b.players_count, b.total_price,
           b.starter_checked_in_at, LOWER(COALESCE(b.booking_status, '')) AS booking_status, b.cancellation_source
    FROM tee_time_bookings b
    JOIN tee_times t ON t.id = b.tee_time_id
    WHERE t.tee_date BETWEEN $1 AND $2 AND NOT COALESCE(t.is_cancelled, false)
"""

TEE_SHEET_SQL = f"""
WITH bookings AS ({PLAYABLE_BOOKINGS}),
counts AS (
    SELECT tee_time_id,
           COUNT(*) FILTER (WHERE booking_status = ANY($3::text[])) AS confirmed,
           COALESCE(SUM(players_count) FILTER (WHERE booking_status = ANY($3::text[])), 0) AS reserved,
           COALESCE(SUM(total_price) FILTER (WHERE booking_status = ANY($3::text[])), 0) AS booked_value,
           COUNT(*) FILTER (WHERE booking_status = ANY($3::text[]) AND starter_checked_in_at IS NOT NULL) AS checked_in,
           COUNT(*) FILTER (WHERE booking_status = 'pending') AS awaiting_payment,
           COUNT(*) FILTER (WHERE booking_status = 'cancelled' AND cancellation_source = 'payment_expiry') AS expired_payment,
           COUNT(*) FILTER (WHERE booking_status = 'cancelled') AS cancelled
    FROM bookings GROUP BY tee_time_id
), slots AS (
    SELECT t.tee_date, t.time_slot,
           CASE WHEN t.is_available THEN COALESCE(t.max_players, 0)
                ELSE COALESCE(c.reserved, 0) END AS bookable_seats,
           COALESCE(c.confirmed, 0) AS confirmed, COALESCE(c.reserved, 0) AS reserved,
           COALESCE(c.booked_value, 0) AS booked_value, COALESCE(c.checked_in, 0) AS checked_in,
           COALESCE(c.awaiting_payment, 0) AS awaiting_payment, COALESCE(c.expired_payment, 0) AS expired_payment,
           COALESCE(c.cancelled, 0) AS cancelled,
           (COALESCE(t.is_available, false) OR COALESCE(c.confirmed, 0) > 0) AS playable
    FROM tee_times t LEFT JOIN counts c ON c.tee_time_id = t.id
    WHERE t.tee_date BETWEEN $1 AND $2 AND NOT COALESCE(t.is_cancelled, false)
)
SELECT EXTRACT(ISODOW FROM tee_date)::int AS weekday, time_slot,
       COUNT(*) FILTER (WHERE playable) AS slots,
       COALESCE(SUM(bookable_seats) FILTER (WHERE playable), 0) AS capacity,
       SUM(reserved) AS reserved, SUM(booked_value) AS booked_value,
       SUM(confirmed) AS confirmed, SUM(awaiting_payment) AS awaiting_payment,
       SUM(expired_payment) AS expired_payment, SUM(cancelled) AS cancelled,
       COALESCE(SUM(confirmed) FILTER (WHERE tee_date < $4), 0) AS past_confirmed,
       COALESCE(SUM(checked_in) FILTER (WHERE tee_date < $4), 0) AS past_checked_in
FROM slots
GROUP BY weekday, time_slot
ORDER BY weekday, CASE time_slot WHEN 'morning' THEN 1 WHEN 'afternoon' THEN 2 ELSE 3 END
"""

REPEAT_FLIGHTS_SQL = f"""
WITH bookings AS ({PLAYABLE_BOOKINGS}),
confirmed AS (
    SELECT id, tee_time_id, account_id FROM bookings WHERE booking_status = ANY($3::text[])
), participants AS (
    SELECT tee_time_id, account_id FROM confirmed
    UNION
    SELECT b.tee_time_id, p.account_id
    FROM confirmed b JOIN tee_time_booking_players p ON p.booking_id = b.id
    WHERE p.account_id IS NOT NULL
), recurring AS (
    SELECT first.account_id AS first_id, second.account_id AS second_id,
           COUNT(*) AS shared_flights, COUNT(DISTINCT t.tee_date) AS shared_days,
           MAX(t.tee_date) AS last_play_date
    FROM participants first
    JOIN participants second ON second.tee_time_id = first.tee_time_id AND second.account_id > first.account_id
    JOIN tee_times t ON t.id = first.tee_time_id
    GROUP BY first.account_id, second.account_id
    HAVING COUNT(DISTINCT t.tee_date) >= 2
)
SELECT r.*, COUNT(*) OVER () AS total_pairs,
       CONCAT_WS(' ', a.first_name, a.last_name) AS first_name,
       CONCAT_WS(' ', b.first_name, b.last_name) AS second_name
FROM recurring r JOIN accounts a ON a.id = r.first_id JOIN accounts b ON b.id = r.second_id
ORDER BY shared_flights DESC, last_play_date DESC, first_id, second_id LIMIT 12
"""

PLAY_SQL = f"""
WITH bookings AS ({PLAYABLE_BOOKINGS}),
bookers AS (
    SELECT account_id, COUNT(DISTINCT tee_time_id) AS flights
    FROM bookings WHERE booking_status = ANY($3::text[]) GROUP BY account_id
), ordinary_rounds AS (
    SELECT r.id, r.is_complete, r.tee_time_booking_id
    FROM rounds r WHERE r.start_date BETWEEN $1 AND $2
    AND r.type IS DISTINCT FROM 'tournament'
    AND NOT EXISTS (SELECT 1 FROM tournament_rounds tr WHERE tr.round_id = r.id)
), events AS (
    SELECT id FROM tournaments WHERE start_date BETWEEN $1 AND $2
    AND status NOT IN ('draft', 'cancelled')
)
SELECT (SELECT COUNT(*) FROM bookers) AS bookers,
       (SELECT COUNT(*) FROM bookers WHERE flights > 1) AS repeat_bookers,
       (SELECT COUNT(*) FROM ordinary_rounds) AS club_rounds,
       (SELECT COUNT(*) FROM ordinary_rounds WHERE is_complete) AS completed_rounds,
       (SELECT COUNT(*) FROM ordinary_rounds WHERE tee_time_booking_id IS NOT NULL) AS booking_linked_rounds,
       (SELECT COUNT(*) FROM events) AS tournaments,
       (SELECT COUNT(*) FROM events e JOIN tournament_registrations r ON r.tournament_id = e.id
          WHERE r.status = 'confirmed' AND (r.registration_role = 'player' OR EXISTS (
            SELECT 1 FROM tournament_registration_roles rr WHERE rr.registration_id = r.id AND rr.role = 'player'
          ))) AS confirmed_tournament_entries
"""

REVENUE_LABELS = {
    "annual_subscription": "Annual subscriptions",
    "membership": "Membership joining and other fees",
    "tee_time": "Tee times",
    "green_fee": "Green fees",
    "tournament": "Tournaments",
    "other": "Other revenue",
}

SHEET_FIELDS = (
    "slots", "capacity", "reserved", "booked_value", "confirmed", "awaiting_payment",
    "expired_payment", "cancelled", "past_confirmed", "past_checked_in",
)


def _purpose(row: dict) -> str:
    code = row["type_code"]
    if code == "annual_subscription" or row.get("fee_kind") == "annual":
        return "annual_subscription"
    return code if code in REVENUE_LABELS else "other"


def _sales_summary(payments: list[dict], refunds: list[dict]) -> dict:
    revenue = {
        key: {"code": key, "label": label, "gross": Decimal(0), "refunded": Decimal(0), "transactions": 0}
        for key, label in REVENUE_LABELS.items()
    }
    annual_members = set()
    for payment in payments:
        purpose = _purpose(payment)
        bucket = revenue[purpose]
        bucket["gross"] += _d(payment["amount"])
        bucket["transactions"] += 1
        if purpose == "annual_subscription":
            member = payment.get("member_account_id") or payment.get("beneficiary_account_id") or payment.get("account_id")
            if member:
                annual_members.add(str(member))
    for refund in refunds:
        revenue[_purpose(refund)]["refunded"] += _d(refund["amount"])
    breakdown = [{**row, "net": row["gross"] - row["refunded"]} for row in revenue.values()]
    return {
        "net_revenue": sum((row["net"] for row in breakdown), Decimal(0)),
        "gross_revenue": sum((row["gross"] for row in breakdown), Decimal(0)),
        "refunds": sum((row["refunded"] for row in breakdown), Decimal(0)),
        "annual_members": len(annual_members),
        "annual": breakdown[0],
        "mix": [row for row in breakdown if row["transactions"] or row["refunded"]],
    }


def operations_recommendations(report: dict) -> list[dict]:
    sales, sheet, play = report["sales"], report["capacity"], report["play"]
    bands = [row for row in report["bands"] if row["capacity"] >= 24 and row["reserved"] / row["capacity"] < 0.55]
    opening = min(bands, key=lambda row: row["reserved"] / row["capacity"], default=None)
    flights = report["flights"]
    recommendations = [{
        "title": "Improve renewal follow-up",
        "detail": (
            f"{sales['annual_members']:,} identified members had an annual payment recorded. "
            "Review unpaid years and send a focused renewal reminder. Track how many renew within 14 days."
            if sales["annual"]["transactions"] else
            "Review unpaid membership years and confirm annual collections were recorded under the right payment type."
        ),
        "href": "/memberships",
        "link_label": "Review memberships",
    }]
    if opening:
        recommendations.append({
            "title": f"Test an off-peak offer on {day_name[opening['weekday'] - 1]} {opening['time_slot']}s",
            "detail": (
                f"{opening['capacity'] - opening['reserved']:,} seats went unbooked across {opening['slots']:,} slots in this band. "
                "Test an offer on eligible slots and measure net revenue per bookable seat against comparable weeks."
            ),
        })
    else:
        recommendations.append({
            "title": "Build a demand baseline",
            "detail": "Use several weeks of tee-sheet data to identify quieter bands. Compare occupancy and net revenue per bookable seat before changing rates.",
        })
    if sheet["expired_payment"]:
        recommendations.append({
            "title": "Investigate payment expiry",
            "detail": (
                f"{sheet['expired_payment']:,} bookings expired before payment. "
                "Check checkout errors and time-to-pay before testing a reminder or adjusting the reservation window."
            ),
        })
    if sheet["past_confirmed"] >= 10 and sheet["past_checked_in"] / sheet["past_confirmed"] < 0.8:
        recommendations.append({
            "title": "Close the check-in recording gap",
            "detail": (
                f"{sheet['past_checked_in'] / sheet['past_confirmed']:.0%} of past confirmed bookings had a check-in recorded. "
                "Review how starters record arrivals before estimating missed visits or changing booking rules."
            ),
        })
    if play["tournaments"]:
        recommendations.append({
            "title": "Compare tournament returns",
            "detail": (
                f"{play['confirmed_tournament_entries']:,} player entries were confirmed across {play['tournaments']:,} tournaments. "
                "Match entry-fee collections to event costs before deciding which formats to repeat."
            ),
        })
    if flights:
        recommendations.append({
            "title": "Make repeat group bookings easier",
            "detail": (
                f"{flights[0]['total_pairs']:,} golfer pairs booked together on multiple dates. "
                "Test a quicker rebooking option or an opt-in group event and measure repeat bookings."
            ),
        })
    return recommendations


class OperationsAnalytics(FinanceReport):
    async def _analytics_window(self, options: dict) -> dict:
        if str(options.get("start") or "").lower() != "all":
            return options
        try:
            end = date.fromisoformat(str(options.get("end") or "")[:10])
        except ValueError:
            raise Error("Choose an end date", 400) from None
        rows = await self.db.select(
            f"""
            SELECT LEAST(
                (SELECT MIN((COALESCE(paid_at, created_at) AT TIME ZONE '{TZ}')::date) FROM payments),
                (SELECT MIN((created_at AT TIME ZONE '{TZ}')::date) FROM wallet_transactions),
                (SELECT MIN(tee_date) FROM tee_times),
                (SELECT MIN(start_date) FROM rounds),
                (SELECT MIN(start_date) FROM tournaments)
            ) AS first_day
            """,
            (),
        )
        first_day = rows[0]["first_day"] if rows else None
        floor = end - timedelta(days=min(ALL_TIME_MAX_DAYS - 1, end.toordinal() - 1))
        return {
            **options,
            "start": min(end, max(floor, first_day or end)).isoformat(),
            "all_time": True,
            "history_capped": bool(first_day and first_day < floor),
        }

    async def operations(self, options: dict, *, include_flights: bool) -> dict:
        options = await self._analytics_window(options)
        window = parse_filters(options)
        start, end = window["start"], window["end"]
        today = club_today()
        if end > today:
            raise Error("Choose an end date through today", 400)

        duration = (end - start).days + 1
        comparison_days = min(duration, start.toordinal() - 1)
        compare_from = start if options.get("all_time") else start - timedelta(days=comparison_days)
        rows = await self.db.select(PAYMENTS_SQL, (compare_from, end))
        payments = [
            dict(row) for row in rows or []
            if row["status"] in COLLECTED and row["type_code"] != "wallet_topup" and row["channel"] != "wallet_credit"
        ]
        refunds = [row for row in await self._refunds(compare_from, end, None) if row["type_code"] != "wallet_topup"]
        current_payments = [row for row in payments if row["day"] >= start]
        current_refunds = [row for row in refunds if row["day"] >= start]
        current = _sales_summary(current_payments, current_refunds)
        previous = None
        if compare_from < start:
            previous = _sales_summary([row for row in payments if row["day"] < start], [row for row in refunds if row["day"] < start])
            previous.update({"start": compare_from, "end": start - timedelta(days=1)})

        use_months = duration > 62
        trend = defaultdict(lambda: {"revenue": Decimal(0), "annual": Decimal(0), "tee_times": Decimal(0)})
        for row, factor in [(payment, 1) for payment in current_payments] + [(refund, -1) for refund in current_refunds]:
            bucket_date = row["day"].replace(day=1) if use_months else row["day"]
            amount = _d(row["amount"]) * factor
            point = trend[bucket_date]
            point["revenue"] += amount
            purpose = _purpose(row)
            if purpose == "annual_subscription":
                point["annual"] += amount
            elif purpose == "tee_time":
                point["tee_times"] += amount

        bands = [dict(row) for row in await self.db.select(TEE_SHEET_SQL, (start, end, CONFIRMED, today)) or []]
        capacity = {key: sum(row[key] for row in bands) for key in SHEET_FIELDS}
        play = await self.db.select(PLAY_SQL, (start, end, CONFIRMED))
        flights = None
        if include_flights:
            flights = [dict(row) for row in await self.db.select(REPEAT_FLIGHTS_SQL, (start, end, CONFIRMED)) or []]
        report = {
            "period": {"start": start, "end": end, "history_capped": bool(options.get("history_capped"))},
            "sales": current, "previous": previous,
            "trend": {
                "cadence": "month" if use_months else "day",
                "points": [{"date": bucket_date, **data} for bucket_date, data in sorted(trend.items())],
            },
            "capacity": capacity, "bands": bands, "play": dict(play[0]),
            "flights": flights,
        }
        return {**report, "recommendations": operations_recommendations(report)}
