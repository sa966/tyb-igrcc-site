-- Player performance analytics
CREATE OR REPLACE VIEW player_performance_analytics AS
WITH round_totals AS (
    SELECT 
        rs.account_id,
        r.id as round_id,
        SUM(rs.strokes) as total_strokes,
        COALESCE(
            -- Try to get par from scorecard first (most accurate)
            (SELECT SUM(COALESCE(h.par, 4))
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id),
            -- Fallback to holes table using hole_number
            (SELECT SUM(COALESCE(h2.par, 4))
             FROM round_scores rs2
             LEFT JOIN holes h2 ON h2.hole_number = rs2.hole_number
             WHERE rs2.round_id = r.id),
            r.hole_count * 4
        ) as total_par
    FROM round_scores rs
    JOIN rounds r ON rs.round_id = r.id
    WHERE r.is_complete = true
    GROUP BY rs.account_id, r.id, r.scorecard_id, r.hole_count
)
SELECT 
    a.id as account_id,
    a.username,
    a.first_name,
    a.last_name,
    g.handicap,
    COUNT(DISTINCT rt.round_id) as total_rounds,
    ROUND(AVG(rt.total_strokes), 2) as average_score,
    MIN(rt.total_strokes) as best_score,
    MAX(rt.total_strokes) as worst_score,
    COUNT(CASE WHEN rt.total_strokes < rt.total_par THEN 1 END) as rounds_under_par,
    COUNT(CASE WHEN rt.total_strokes = rt.total_par THEN 1 END) as rounds_par,
    COUNT(CASE WHEN rt.total_strokes > rt.total_par THEN 1 END) as rounds_over_par,
    ROUND(COUNT(CASE WHEN rt.total_strokes < rt.total_par THEN 1 END)::DECIMAL / NULLIF(COUNT(DISTINCT rt.round_id), 0) * 100, 2) as under_par_percentage,
    MAX(r.start_date) as last_round_date,
    MIN(r.start_date) as first_round_date
FROM accounts a
JOIN golfers g ON a.id = g.account_id
LEFT JOIN round_totals rt ON a.id = rt.account_id
LEFT JOIN rounds r ON rt.round_id = r.id
WHERE a.is_active = true AND a.account_type = 'golfer'
GROUP BY a.id, a.username, a.first_name, a.last_name, g.handicap;

-- Tee time utilization analytics
CREATE OR REPLACE VIEW tee_time_utilization_analytics AS
SELECT 
    tt.tee_date,
    EXTRACT(HOUR FROM tt.tee_time) as tee_hour,
    COUNT(tt.id) as total_tee_times,
    COUNT(ttb.id) as booked_tee_times,
    ROUND(COUNT(ttb.id)::DECIMAL / COUNT(tt.id) * 100, 2) as utilization_percentage,
    AVG(tt.final_price) as average_price,
    SUM(ttb.total_price) as total_revenue,
    AVG(ttb.players_count) as average_group_size
FROM tee_times tt
LEFT JOIN tee_time_bookings ttb ON tt.id = ttb.tee_time_id AND ttb.booking_status = 'confirmed'
WHERE tt.is_available = true
GROUP BY tt.tee_date, EXTRACT(HOUR FROM tt.tee_time)
ORDER BY tee_date, tee_hour;

-- Revenue analytics
CREATE OR REPLACE VIEW revenue_analytics AS
SELECT 
    DATE_TRUNC(
        'month',
        COALESCE(ttb.updated_at, ttb.booking_date, ttb.created_at)
    ) AS revenue_month,
    COUNT(ttb.id) AS total_bookings,
    SUM(ttb.total_price) AS total_revenue,
    AVG(ttb.total_price) AS average_booking_value,
    COUNT(DISTINCT ttb.account_id) AS unique_customers,
    SUM(ttb.players_count) AS total_players,
    AVG(ttb.players_count) AS average_group_size
FROM tee_time_bookings ttb
WHERE ttb.booking_status IN ('confirmed', 'success')
GROUP BY DATE_TRUNC(
    'month',
    COALESCE(ttb.updated_at, ttb.booking_date, ttb.created_at)
)
ORDER BY revenue_month;

-- Player handicap progression analytics
CREATE OR REPLACE VIEW handicap_progression_analytics AS
SELECT 
    a.id as account_id,
    a.username,
    a.first_name,
    a.last_name,
    r.start_date as round_date,
    SUM(rs.strokes) as strokes,
    COALESCE(
        -- Try to get par from scorecard first (most accurate)
        (SELECT SUM(COALESCE(h.par, 4))
         FROM scorecard_holes sh
         JOIN holes h ON h.id = sh.hole_id
         WHERE sh.scorecard_id = r.scorecard_id),
        -- Fallback to holes table using hole_number
        (SELECT SUM(COALESCE(h2.par, 4))
         FROM round_scores rs2
         LEFT JOIN holes h2 ON h2.hole_number = rs2.hole_number
         WHERE rs2.round_id = r.id),
        r.hole_count * 4  -- Fallback: assume par 4 average
    ) as par_total,
    SUM(rs.strokes) - COALESCE(
        -- Try to get par from scorecard first (most accurate)
        (SELECT SUM(COALESCE(h.par, 4))
         FROM scorecard_holes sh
         JOIN holes h ON h.id = sh.hole_id
         WHERE sh.scorecard_id = r.scorecard_id),
        -- Fallback to holes table using hole_number
        (SELECT SUM(COALESCE(h2.par, 4))
         FROM round_scores rs2
         LEFT JOIN holes h2 ON h2.hole_number = rs2.hole_number
         WHERE rs2.round_id = r.id),
        r.hole_count * 4
    ) as score_to_par,
    g.handicap as current_handicap,
    LAG(SUM(rs.strokes)) OVER (PARTITION BY a.id ORDER BY r.start_date) as previous_score,
    SUM(rs.strokes) - LAG(SUM(rs.strokes)) OVER (PARTITION BY a.id ORDER BY r.start_date) as score_change
FROM accounts a
JOIN golfers g ON a.id = g.account_id
JOIN round_scores rs ON a.id = rs.account_id
JOIN rounds r ON rs.round_id = r.id
WHERE a.is_active = true 
AND a.account_type = 'golfer'
AND r.is_complete = true
GROUP BY a.id, a.username, a.first_name, a.last_name, r.id, r.start_date, r.scorecard_id, r.hole_count, g.handicap
ORDER BY a.id, r.start_date;

-- Where each payment's money came from. paystack = gateway money; manual =
-- cash / transfer recorded by staff; wallet_spend = paid out of a wallet
-- balance; wallet_credit = wallet credit added by staff (no money taken);
-- apple = App Store (not used by the club). Cash received is paystack +
-- manual; revenue is in revenue_lines (same definitions as the financial
-- report). paid_day is the club (Lagos) day.
CREATE OR REPLACE VIEW payment_sources AS
SELECT
    p.id,
    p.amount,
    p.status,
    COALESCE(p.paid_at, p.created_at) AS paid_on,
    CASE
        WHEN LOWER(COALESCE(g.name, '')) = 'paystack' AND NOT COALESCE(p.is_manual, FALSE) THEN 'paystack'
        WHEN LOWER(COALESCE(g.name, '')) = 'wallet' AND LOWER(COALESCE(p.method, '')) = 'wallet' THEN 'wallet_spend'
        WHEN LOWER(COALESCE(g.name, '')) = 'wallet' THEN 'wallet_credit'
        WHEN LOWER(COALESCE(g.name, '')) = 'apple_iap' THEN 'apple'
        ELSE 'manual'
    END AS source,
    (COALESCE(p.paid_at, p.created_at) AT TIME ZONE 'Africa/Lagos')::date AS paid_day,
    COALESCE(pt.code, p.metadata->>'payment_type') AS type_code
FROM payments p
LEFT JOIN payment_gateways g ON g.id = p.gateway_id
LEFT JOIN payment_types pt ON pt.id = p.payment_type_id;

-- Payments counted on the dashboard (all of them, matching Paystack).
CREATE OR REPLACE VIEW reported_payments AS
SELECT * FROM payment_sources;

-- Revenue earned, one line per sale (on the day paid) and per refund to a
-- wallet (negative, on the day refunded): goods and services paid for by
-- Paystack, cash / transfer or a wallet. Wallet top-ups are money held for
-- members, not revenue, so wallet money is counted once, when spent.
CREATE OR REPLACE VIEW revenue_lines AS
SELECT ps.paid_day AS day, ps.amount, ps.type_code, ps.source
FROM reported_payments ps
WHERE LOWER(COALESCE(ps.status, '')) IN ('completed', 'success', 'successful', 'paid', 'refunded', 'partially_refunded', 'refund_pending')
  AND COALESCE(ps.type_code, '') <> 'wallet_topup'
  AND ps.source IN ('paystack', 'manual', 'wallet_spend')
UNION ALL
SELECT (wt.created_at AT TIME ZONE 'Africa/Lagos')::date, -wt.amount, ps.type_code, 'refund'
FROM wallet_transactions wt
JOIN reported_payments ps ON ps.id = wt.payment_id
WHERE wt.type = 'refund'
  AND COALESCE(ps.type_code, '') <> 'wallet_topup'
  AND ps.source IN ('paystack', 'manual', 'wallet_spend');

-- Dashboard overview metrics
CREATE OR REPLACE VIEW dashboard_overview_metrics AS
SELECT
    (SELECT COUNT(*) FROM accounts) AS total_accounts,
    (SELECT COUNT(*) FROM accounts WHERE is_active = true) AS active_accounts,
    (SELECT COUNT(*) FROM accounts WHERE is_verified = true) AS verified_accounts,
    (SELECT COUNT(*) FROM golfers) AS total_golfers,
    (SELECT COUNT(*) FROM membership_plans) AS total_membership_plans,
    (SELECT COUNT(*) FROM membership_plans WHERE is_active = true) AS active_membership_plans,
    (SELECT COUNT(*) FROM account_memberships) AS total_memberships,
    -- Members (people, not rows) with a membership in force today; the
    -- register keeps one row per member per year, so counting rows counted
    -- every past year too.
    (
        SELECT COUNT(DISTINCT account_id)
        FROM account_memberships
        WHERE status IN ('active', 'new', 'paid')
          AND start_date <= CURRENT_DATE
          AND (end_date IS NULL OR end_date >= CURRENT_DATE)
    ) AS active_memberships,
    (
        SELECT COUNT(DISTINCT account_id)
        FROM account_memberships
        WHERE status = 'pending'
          AND (end_date IS NULL OR end_date >= CURRENT_DATE)
    ) AS pending_memberships,
    (SELECT COUNT(*) FROM account_memberships WHERE status = 'cancelled') AS cancelled_memberships,
    (SELECT COUNT(*) FROM payments) AS total_payments,
    (SELECT COUNT(*) FROM payments WHERE status IN ('success', 'completed')) AS successful_payments,
    (SELECT COUNT(*) FROM payments WHERE status IN ('pending', 'processing')) AS pending_payments,
    (SELECT COUNT(*) FROM payments WHERE status = 'failed') AS failed_payments,
    (
        -- Cash received (Paystack + cash / transfer), all time.
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments
        WHERE LOWER(COALESCE(status, '')) IN ('completed', 'success', 'successful', 'paid', 'refunded', 'partially_refunded', 'refund_pending') AND source IN ('paystack', 'manual')
    ) AS total_payment_amount,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM revenue_lines
    ) AS total_revenue,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM revenue_lines WHERE day = (NOW() AT TIME ZONE 'Africa/Lagos')::date
    ) AS revenue_today,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM revenue_lines
        WHERE day BETWEEN DATE_TRUNC('week', (NOW() AT TIME ZONE 'Africa/Lagos')::date)::date AND (NOW() AT TIME ZONE 'Africa/Lagos')::date
    ) AS revenue_this_week,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM revenue_lines
        WHERE DATE_TRUNC('month', day) = DATE_TRUNC('month', (NOW() AT TIME ZONE 'Africa/Lagos')::date)
    ) AS revenue_this_month,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM revenue_lines
        WHERE DATE_TRUNC('year', day) = DATE_TRUNC('year', (NOW() AT TIME ZONE 'Africa/Lagos')::date)
    ) AS revenue_this_year,
    (
        SELECT COALESCE(SUM(p.amount), 0)::numeric(12, 2)
        FROM payments p
        WHERE p.status IN ('pending', 'processing')
    ) AS pending_revenue,
    (
        SELECT COALESCE(SUM(p.amount), 0)::numeric(12, 2)
        FROM payments p
        WHERE p.status = 'failed'
    ) AS failed_revenue,
    (
        SELECT COALESCE(SUM(p.amount), 0)::numeric(12, 2)
        FROM payments p
        WHERE p.status = 'refunded'
    ) AS refunded_revenue,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments ps
        WHERE ps.status IN ('success', 'completed')
          AND EXISTS (SELECT 1 FROM account_memberships am WHERE am.payment_id = ps.id)
    ) AS membership_revenue,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments ps
        WHERE ps.status IN ('success', 'completed')
          AND EXISTS (SELECT 1 FROM account_memberships am WHERE am.payment_id = ps.id)
          AND ps.paid_day = (NOW() AT TIME ZONE 'Africa/Lagos')::date
    ) AS membership_revenue_today,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments ps
        WHERE ps.status IN ('success', 'completed')
          AND EXISTS (SELECT 1 FROM account_memberships am WHERE am.payment_id = ps.id)
          AND ps.paid_day BETWEEN DATE_TRUNC('week', (NOW() AT TIME ZONE 'Africa/Lagos')::date)::date AND (NOW() AT TIME ZONE 'Africa/Lagos')::date
    ) AS membership_revenue_this_week,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments ps
        WHERE ps.status IN ('success', 'completed')
          AND EXISTS (SELECT 1 FROM account_memberships am WHERE am.payment_id = ps.id)
          AND DATE_TRUNC('month', ps.paid_day) = DATE_TRUNC('month', (NOW() AT TIME ZONE 'Africa/Lagos')::date)
    ) AS membership_revenue_this_month,
    (SELECT COUNT(*) FROM tee_time_bookings) AS total_tee_time_bookings,
    (
        SELECT COUNT(*)
        FROM tee_time_bookings
        WHERE booking_status IN ('confirmed', 'success')
    ) AS confirmed_tee_time_bookings,
    (
        SELECT COUNT(*)
        FROM tee_time_bookings
        WHERE booking_status = 'cancelled'
    ) AS cancelled_tee_time_bookings,
    (
        SELECT COUNT(*)
        FROM tee_time_bookings
        WHERE booking_status = 'pending'
    ) AS pending_tee_time_bookings,
    -- Money kept from tee time bookings: confirmed ones in full, and paid
    -- ones later cancelled net of what was refunded.
    (
        SELECT COALESCE(SUM(ttb.total_price - COALESCE(ttb.refund_amount, 0)), 0)::numeric(12, 2)
        FROM tee_time_bookings ttb
        WHERE ttb.booking_status IN ('confirmed', 'success')
           OR (ttb.booking_status = 'cancelled' AND ttb.refund_amount IS NOT NULL)
    ) AS tee_time_revenue,
    (
        SELECT COALESCE(
            SUM(CASE WHEN ttb.booking_status IN ('confirmed', 'success') THEN ttb.total_price ELSE 0 END) - 
            SUM(COALESCE(ttb.refund_amount, 0)),
            0
        )::numeric(12, 2)
        FROM tee_time_bookings ttb
        WHERE DATE(COALESCE(ttb.updated_at, ttb.booking_date, ttb.created_at)) = CURRENT_DATE
    ) AS tee_time_revenue_today,
    (
        SELECT COALESCE(
            SUM(CASE WHEN ttb.booking_status IN ('confirmed', 'success') THEN ttb.total_price ELSE 0 END) - 
            SUM(COALESCE(ttb.refund_amount, 0)),
            0
        )::numeric(12, 2)
        FROM tee_time_bookings ttb
        WHERE COALESCE(ttb.updated_at, ttb.booking_date, ttb.created_at) >= DATE_TRUNC('week', CURRENT_DATE::timestamp)
    ) AS tee_time_revenue_this_week,
    (
        SELECT COALESCE(
            SUM(CASE WHEN ttb.booking_status IN ('confirmed', 'success') THEN ttb.total_price ELSE 0 END) - 
            SUM(COALESCE(ttb.refund_amount, 0)),
            0
        )::numeric(12, 2)
        FROM tee_time_bookings ttb
        WHERE DATE_TRUNC('month', COALESCE(ttb.updated_at, ttb.booking_date, ttb.created_at)) = DATE_TRUNC('month', CURRENT_DATE::timestamp)
    ) AS tee_time_revenue_this_month,
    (SELECT COUNT(*) FROM rounds) AS total_rounds,
    (SELECT COUNT(*) FROM rounds WHERE is_complete = true) AS completed_rounds,
    (
        SELECT COUNT(*)
        FROM rounds
        WHERE is_complete = false
          AND (
              start_date < CURRENT_DATE
              OR (
                  start_date = CURRENT_DATE
                  AND (start_time IS NULL OR start_time <= CURRENT_TIME)
              )
          )
    ) AS active_rounds,
    (
        SELECT COUNT(*)
        FROM rounds
        WHERE is_complete = false
          AND (
              start_date > CURRENT_DATE
              OR (
                  start_date = CURRENT_DATE
                  AND start_time IS NOT NULL
                  AND start_time > CURRENT_TIME
              )
          )
    ) AS upcoming_rounds,
    (SELECT COUNT(*) FROM practice_sessions) AS total_practice_sessions,
    (SELECT COUNT(*) FROM tournaments) AS total_tournaments,
    (SELECT COUNT(*) FROM tournaments WHERE is_active = true) AS active_tournaments,
    (
        SELECT COUNT(*)
        FROM tournaments
        WHERE start_date >= CURRENT_DATE
          AND (status IS NULL OR status NOT IN ('completed', 'cancelled'))
    ) AS upcoming_tournaments,
    (SELECT COUNT(*) FROM tournament_registrations) AS total_tournament_registrations,
    (
        SELECT COUNT(*)
        FROM tournament_registrations
        WHERE status = 'confirmed'
    ) AS confirmed_tournament_registrations,
    (SELECT COUNT(*) FROM notifications) AS total_notifications,
    (SELECT COUNT(*) FROM notifications WHERE is_read = false) AS unread_notifications,
    (
        SELECT COUNT(*)
        FROM messages
        WHERE is_deleted = false
    ) AS total_messages,
    (
        SELECT COUNT(*)
        FROM sessions
        WHERE status = 'active'
    ) AS active_sessions,
    (SELECT COALESCE(SUM(balance), 0)::numeric(12, 2) FROM wallets) AS total_wallet_balance,
    (SELECT COUNT(*) FROM wallets WHERE balance > 0) AS funded_wallets,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2)
        FROM wallet_transactions
        WHERE type = 'topup' AND (created_at AT TIME ZONE 'Africa/Lagos')::date = (NOW() AT TIME ZONE 'Africa/Lagos')::date
    ) AS wallet_topups_today,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2)
        FROM wallet_transactions
        WHERE type = 'topup'
          AND (created_at AT TIME ZONE 'Africa/Lagos')::date BETWEEN DATE_TRUNC('week', (NOW() AT TIME ZONE 'Africa/Lagos')::date)::date AND (NOW() AT TIME ZONE 'Africa/Lagos')::date
    ) AS wallet_topups_this_week,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2)
        FROM wallet_transactions
        WHERE type = 'debit' AND payment_id IS NOT NULL
          AND (created_at AT TIME ZONE 'Africa/Lagos')::date BETWEEN DATE_TRUNC('week', (NOW() AT TIME ZONE 'Africa/Lagos')::date)::date AND (NOW() AT TIME ZONE 'Africa/Lagos')::date
    ) AS wallet_spend_this_week,
    -- Appended columns (CREATE OR REPLACE VIEW only allows new columns last).
    (SELECT COUNT(*) FROM accounts WHERE account_type = 'golfer') AS golfer_accounts,
    (
        SELECT COUNT(*)
        FROM accounts
        WHERE account_type = 'golfer' AND password_hash IS NOT NULL
    ) AS app_users,
    (
        SELECT COALESCE(SUM(ttb.total_price - COALESCE(ttb.refund_amount, 0)), 0)::numeric(12, 2)
        FROM tee_time_bookings ttb
        JOIN tee_times tt ON tt.id = ttb.tee_time_id
        WHERE (ttb.booking_status IN ('confirmed', 'success')
               OR (ttb.booking_status = 'cancelled' AND ttb.refund_amount IS NOT NULL))
          AND DATE_TRUNC('month', tt.tee_date) = DATE_TRUNC('month', CURRENT_DATE)
    ) AS tee_time_revenue_month_by_tee_date,
    (
        SELECT COUNT(*)
        FROM tee_time_bookings ttb
        JOIN tee_times tt ON tt.id = ttb.tee_time_id
        WHERE ttb.booking_status IN ('confirmed', 'success')
          AND DATE_TRUNC('month', tt.tee_date) = DATE_TRUNC('month', CURRENT_DATE)
    ) AS confirmed_tee_time_bookings_month,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments
        WHERE LOWER(COALESCE(status, '')) IN ('completed', 'success', 'successful', 'paid', 'refunded', 'partially_refunded', 'refund_pending') AND source = 'paystack'
          AND DATE_TRUNC('year', paid_day) = DATE_TRUNC('year', (NOW() AT TIME ZONE 'Africa/Lagos')::date)
    ) AS paystack_revenue_this_year,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments
        WHERE LOWER(COALESCE(status, '')) IN ('completed', 'success', 'successful', 'paid', 'refunded', 'partially_refunded', 'refund_pending') AND source = 'manual'
          AND DATE_TRUNC('year', paid_day) = DATE_TRUNC('year', (NOW() AT TIME ZONE 'Africa/Lagos')::date)
    ) AS manual_revenue_this_year,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments
        WHERE status IN ('success', 'completed') AND source = 'wallet_spend'
          AND DATE_TRUNC('year', paid_day) = DATE_TRUNC('year', (NOW() AT TIME ZONE 'Africa/Lagos')::date)
    ) AS wallet_spend_this_year,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments
        WHERE LOWER(COALESCE(status, '')) IN ('completed', 'success', 'successful', 'paid', 'refunded', 'partially_refunded', 'refund_pending') AND source = 'paystack'
    ) AS paystack_revenue_total,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments
        WHERE LOWER(COALESCE(status, '')) IN ('completed', 'success', 'successful', 'paid', 'refunded', 'partially_refunded', 'refund_pending') AND source = 'manual'
    ) AS manual_revenue_total,
    (
        SELECT COALESCE(SUM(amount), 0)::numeric(12, 2) FROM reported_payments
        WHERE status IN ('success', 'completed') AND source = 'wallet_spend'
    ) AS wallet_spend_total;

-- Dashboard membership summary
DROP VIEW IF EXISTS dashboard_membership_summary CASCADE;
CREATE VIEW dashboard_membership_summary AS
SELECT
    mp.id AS membership_plan_id,
    mp.plan_name,
    mp.membership_type,
    mp.duration_months,
    mp.base_price,
    mp.recurring_fee,
    mp.paystack_plan_code,
    mp.final_price,
    mp.discount_percentage,
    COALESCE(mp.benefits, '{}'::jsonb) AS benefits,
    COUNT(am.id) AS total_members,
    COUNT(*) FILTER (WHERE LOWER(am.status) IN ('active', 'new', 'paid') AND am.end_date >= CURRENT_DATE) AS active_members,
    COUNT(*) FILTER (WHERE am.status = 'pending') AS pending_members,
    COUNT(*) FILTER (WHERE am.status = 'cancelled') AS cancelled_members,
    COUNT(*) FILTER (WHERE am.status = 'expired') AS expired_members,
    COALESCE(
        SUM(
            CASE
                WHEN pay.status IN ('success', 'completed') THEN pay.amount
                ELSE 0
            END
        ),
        0
    )::numeric(12, 2) AS total_revenue,
    MIN(am.start_date) AS first_start_date,
    MAX(am.end_date) AS last_end_date
FROM membership_plans mp
LEFT JOIN account_memberships am ON am.membership_plan_id = mp.id
LEFT JOIN payments pay ON pay.id = am.payment_id
GROUP BY
    mp.id,
    mp.plan_name,
    mp.membership_type,
    mp.duration_months,
    mp.base_price,
    mp.recurring_fee,
    mp.paystack_plan_code,
    mp.final_price,
    mp.discount_percentage,
    mp.benefits;

-- Dashboard payment summary
CREATE OR REPLACE VIEW dashboard_payment_summary AS
SELECT
    paid_day AS payment_date,
    COUNT(*) AS total_payments,
    COUNT(*) FILTER (WHERE status IN ('success', 'completed')) AS successful_payments,
    COUNT(*) FILTER (WHERE status IN ('pending', 'processing')) AS pending_payments,
    COUNT(*) FILTER (WHERE status = 'failed') AS failed_payments,
    COUNT(*) FILTER (WHERE status = 'refunded') AS refunded_payments,
    -- New money only (Paystack + cash / transfer): wallet spends were already
    -- counted at top-up, and staff wallet credits bring no money in.
    COALESCE(
        SUM(amount) FILTER (WHERE status IN ('success', 'completed') AND source IN ('paystack', 'manual')),
        0
    )::numeric(12, 2) AS total_success_amount,
    COALESCE(SUM(amount), 0)::numeric(12, 2) AS gross_amount,
    COALESCE(SUM(amount) FILTER (WHERE status IN ('success', 'completed') AND source = 'paystack'), 0)::numeric(12, 2) AS paystack_amount,
    COALESCE(SUM(amount) FILTER (WHERE status IN ('success', 'completed') AND source = 'manual'), 0)::numeric(12, 2) AS manual_amount,
    COALESCE(SUM(amount) FILTER (WHERE status IN ('success', 'completed') AND source = 'wallet_spend'), 0)::numeric(12, 2) AS wallet_spend_amount
FROM reported_payments
GROUP BY paid_day
ORDER BY payment_date DESC;

-- Dashboard active and upcoming tournaments summary
CREATE OR REPLACE VIEW dashboard_active_tournaments AS
SELECT
    t.id AS tournament_id,
    t.name AS tournament_name,
    t.format,
    t.status,
    t.start_date,
    t.end_date,
    t.number_of_rounds,
    t.is_active,
    COUNT(DISTINCT tr.round_id) AS scheduled_rounds,
    COUNT(DISTINCT tr.round_id) FILTER (WHERE r.is_complete = true) AS completed_rounds,
    COUNT(DISTINCT tr.round_id) FILTER (WHERE r.is_complete = false OR r.is_complete IS NULL) AS remaining_rounds,
    MIN(r.start_date) AS first_round_date,
    MAX(r.start_date) AS last_round_date,
    COUNT(DISTINCT treg.id) AS total_registrations,
    COUNT(DISTINCT treg.id) FILTER (WHERE treg.status = 'confirmed') AS confirmed_registrations,
    COUNT(DISTINCT treg.id) FILTER (WHERE treg.status = 'pending') AS pending_registrations,
    COUNT(DISTINCT treg.id) FILTER (WHERE treg.status = 'cancelled') AS cancelled_registrations,
    COUNT(DISTINCT tt.id) AS total_teams,
    COUNT(DISTINCT trr.id) AS recorded_results,
    CASE
        WHEN t.start_date > CURRENT_DATE THEN 'upcoming'
        ELSE 'active'
    END AS status_category
FROM tournaments t
LEFT JOIN tournament_rounds tr ON tr.tournament_id = t.id
LEFT JOIN rounds r ON r.id = tr.round_id
LEFT JOIN tournament_registrations treg ON treg.tournament_id = t.id
LEFT JOIN tournament_teams tt ON tt.tournament_id = t.id
LEFT JOIN tournament_results trr ON trr.tournament_id = t.id
WHERE
    (
        t.is_active = true
        AND (t.status IS NULL OR t.status NOT IN ('completed', 'cancelled') OR t.end_date >= CURRENT_DATE)
    )
    OR (
        t.start_date >= CURRENT_DATE
        AND (t.status IS NULL OR t.status NOT IN ('completed', 'cancelled'))
    )
GROUP BY
    t.id,
    t.name,
    t.format,
    t.status,
    t.start_date,
    t.end_date,
    t.number_of_rounds,
    t.is_active,
    status_category;

-- Dashboard active rounds summary
CREATE OR REPLACE VIEW dashboard_active_rounds AS
SELECT
    r.id AS round_id,
    r.name AS round_name,
    r.type AS round_type,
    r.start_date,
    r.start_time,
    r.end_date,
    r.hole_type,
    r.hole_count,
    r.is_complete,
    r.created_by,
    COUNT(DISTINCT rp.account_id) AS participant_count,
    COUNT(DISTINCT rp.account_id) FILTER (WHERE rp.status = 'active') AS active_participants,
    COUNT(DISTINCT rp.account_id) FILTER (WHERE rp.status = 'completed') AS completed_participants,
    COUNT(DISTINCT rp.account_id) FILTER (WHERE rp.status = 'invited') AS invited_participants,
    tr.tournament_id,
    t.name AS tournament_name,
    t.status AS tournament_status,
    CASE
        WHEN r.start_date > CURRENT_DATE THEN 'upcoming'
        WHEN r.start_date = CURRENT_DATE AND (r.start_time IS NULL OR r.start_time > CURRENT_TIME) THEN 'upcoming'
        ELSE 'active'
    END AS status_category
FROM rounds r
LEFT JOIN round_participants rp ON rp.round_id = r.id
LEFT JOIN tournament_rounds tr ON tr.round_id = r.id
LEFT JOIN tournaments t ON t.id = tr.tournament_id
WHERE r.is_complete = false
GROUP BY
    r.id,
    r.name,
    r.type,
    r.start_date,
    r.start_time,
    r.end_date,
    r.hole_type,
    r.hole_count,
    r.is_complete,
    r.created_by,
    tr.tournament_id,
    t.name,
    t.status;

-- Dashboard round leaderboards
CREATE OR REPLACE VIEW dashboard_round_leaderboards AS
WITH player_scores AS (
    SELECT
        rs.round_id,
        r.name AS round_name,
        r.start_date,
        r.is_complete,
        tr.tournament_id,
        t.name AS tournament_name,
        a.id AS account_id,
        a.username,
        a.first_name,
        a.last_name,
        SUM(rs.strokes)::INTEGER AS total_strokes,
        SUM(rs.strokes) - COALESCE(
            -- Try to get par from scorecard first (most accurate)
            (SELECT SUM(COALESCE(h.par, 4))
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id),
            -- Fallback to holes table using hole_number
            (SELECT SUM(COALESCE(h2.par, 4))
             FROM round_scores rs2
             LEFT JOIN holes h2 ON h2.hole_number = rs2.hole_number
             WHERE rs2.round_id = rs.round_id),
            r.hole_count * 4
        )::INTEGER AS score_to_par,
        MAX(rs.updated_at) AS last_updated
    FROM round_scores rs
    JOIN rounds r ON r.id = rs.round_id
    JOIN accounts a ON a.id = rs.account_id
    LEFT JOIN tournament_rounds tr ON tr.round_id = r.id
    LEFT JOIN tournaments t ON t.id = tr.tournament_id
    GROUP BY
        rs.round_id,
        r.name,
        r.start_date,
        r.is_complete,
        r.scorecard_id,
        r.hole_count,
        tr.tournament_id,
        t.name,
        a.id,
        a.username,
        a.first_name,
        a.last_name
)
SELECT
    round_id,
    round_name,
    start_date,
    is_complete,
    tournament_id,
    tournament_name,
    account_id,
    username,
    first_name,
    last_name,
    total_strokes,
    score_to_par,
    last_updated,
    ROW_NUMBER() OVER (PARTITION BY round_id ORDER BY total_strokes ASC, account_id) AS position
FROM player_scores
ORDER BY round_id, position;
