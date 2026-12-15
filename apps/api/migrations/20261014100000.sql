-- Player stats: average/best/worst were computed from per-HOLE strokes
-- (e.g. "Avg score 2.8", "Best round 1"). Redefine update_user_statistics to
-- use gross round totals over completed 18-hole rounds (same definition as
-- schema/03-functions.sql, which `make migrate` re-applies afterwards), then
-- recompute every player's stored statistics.
CREATE OR REPLACE FUNCTION update_user_statistics(account_uuid UUID)
RETURNS VOID AS $$
DECLARE
    total_rounds_count INTEGER;
    avg_score DECIMAL(5,2);
    best_score_val INTEGER;
    worst_score_val INTEGER;
    total_condors_count INTEGER;
    total_albatrosses_count INTEGER;
    total_eagles_count INTEGER;
    total_birdies_count INTEGER;
    total_pars_count INTEGER;
    total_bogeys_count INTEGER;
    total_double_bogeys_count INTEGER;
    total_triple_bogeys_count INTEGER;
    hole_par INTEGER;
    strokes_to_par INTEGER;
BEGIN
    -- Basic round statistics. Average/best/worst are gross ROUND totals over
    -- completed 18-hole rounds (the app labels them "Avg score (18)"), not
    -- per-hole strokes; total_rounds counts every completed round played.
    WITH round_totals AS (
        SELECT r.id, SUM(rs.strokes) AS gross, COUNT(DISTINCT rs.hole_number) AS holes
        FROM rounds r
        JOIN round_scores rs ON r.id = rs.round_id
        WHERE rs.account_id = account_uuid AND r.is_complete = true
        GROUP BY r.id
    )
    SELECT
        COUNT(*),
        ROUND(AVG(gross) FILTER (WHERE holes >= 18), 2),
        MIN(gross) FILTER (WHERE holes >= 18),
        MAX(gross) FILTER (WHERE holes >= 18)
    INTO total_rounds_count, avg_score, best_score_val, worst_score_val
    FROM round_totals;
    
    -- Calculate all scoring statistics from strokes vs par (using scorecard data when available)
    SELECT 
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            -- Try to get par from scorecard first (most accurate)
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            -- Fallback to holes table
            h2.par,
            4
        )) = -4 THEN 1 END),  -- Condor: 4 under par
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            h2.par,
            4
        )) = -3 THEN 1 END),  -- Albatross: 3 under par
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            h2.par,
            4
        )) = -2 THEN 1 END),  -- Eagle: 2 under par
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            h2.par,
            4
        )) = -1 THEN 1 END),  -- Birdie: 1 under par
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            h2.par,
            4
        )) = 0 THEN 1 END),   -- Par: even
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            h2.par,
            4
        )) = 1 THEN 1 END),    -- Bogey: 1 over par
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            h2.par,
            4
        )) = 2 THEN 1 END),    -- Double Bogey: 2 over par
        COUNT(CASE WHEN (rs.strokes - COALESCE(
            (SELECT h.par
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id
               AND h.hole_number = rs.hole_number
             LIMIT 1),
            h2.par,
            4
        )) >= 3 THEN 1 END)   -- Triple+ Bogey: 3+ over par
    INTO total_condors_count, total_albatrosses_count, total_eagles_count,
         total_birdies_count, total_pars_count, total_bogeys_count,
         total_double_bogeys_count, total_triple_bogeys_count
    FROM round_scores rs
    JOIN rounds r ON rs.round_id = r.id
    LEFT JOIN holes h2 ON rs.hole_number = h2.hole_number
    WHERE rs.account_id = account_uuid AND r.is_complete = true;
    
    -- Insert or update user statistics
    INSERT INTO account_statistics (
        account_id, total_rounds, average_score, best_score, worst_score,
        total_condors, total_albatrosses, total_eagles, total_birdies,
        total_pars, total_bogeys, total_double_bogeys, total_triple_bogeys,
        last_updated
    ) VALUES (
        account_uuid, total_rounds_count, avg_score, best_score_val, worst_score_val,
        total_condors_count, total_albatrosses_count, total_eagles_count,
        total_birdies_count, total_pars_count, total_bogeys_count,
        total_double_bogeys_count, total_triple_bogeys_count, CURRENT_TIMESTAMP
    )
    ON CONFLICT (account_id) DO UPDATE SET
        total_rounds = EXCLUDED.total_rounds,
        average_score = EXCLUDED.average_score,
        best_score = EXCLUDED.best_score,
        worst_score = EXCLUDED.worst_score,
        total_condors = EXCLUDED.total_condors,
        total_albatrosses = EXCLUDED.total_albatrosses,
        total_eagles = EXCLUDED.total_eagles,
        total_birdies = EXCLUDED.total_birdies,
        total_pars = EXCLUDED.total_pars,
        total_bogeys = EXCLUDED.total_bogeys,
        total_double_bogeys = EXCLUDED.total_double_bogeys,
        total_triple_bogeys = EXCLUDED.total_triple_bogeys,
        last_updated = EXCLUDED.last_updated;
END;
$$ LANGUAGE plpgsql;

DO $$
DECLARE
  a uuid;
BEGIN
  FOR a IN SELECT DISTINCT account_id FROM round_scores WHERE account_id IS NOT NULL LOOP
    PERFORM update_user_statistics(a);
  END LOOP;
END;
$$;
