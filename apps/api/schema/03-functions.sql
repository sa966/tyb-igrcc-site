CREATE SEQUENCE IF NOT EXISTS membership_seq;
CREATE SEQUENCE IF NOT EXISTS tybid_seq;

-- Function to calculate user handicap based on recent rounds
-- Uses simplified formula: (Score - Par) * 113.0 / 130
-- Note: This is a simplified approximation. Standard handicap calculation uses
-- Course Rating and Slope Rating, but since those are not in the schema,
-- this simplified formula is used instead.
CREATE OR REPLACE FUNCTION calculate_handicap(account_uuid UUID)
RETURNS DECIMAL(4,1) AS $$
DECLARE
    handicap DECIMAL(4,1);
    differentials DECIMAL(4,1)[];
    sorted_differentials DECIMAL(4,1)[];
    rounds_to_use INTEGER;
    rounds_to_drop INTEGER;
BEGIN
    -- Get the most recent 20 differentials for the user
    -- Uses scorecard data when available, falls back to holes table
    SELECT ARRAY_AGG(
        ROUND(((SUM(rs.strokes) - COALESCE(
            -- Try to get par from scorecard first
            (SELECT SUM(COALESCE(h.par, 4))
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id),
            -- Fallback to holes table using hole_number
            (SELECT SUM(COALESCE(h2.par, 4))
             FROM round_scores rs2
             LEFT JOIN holes h2 ON h2.hole_number = rs2.hole_number
             WHERE rs2.round_id = r.id
             GROUP BY rs2.round_id),
            r.hole_count * 4
        )) * 113.0 / 130)::DECIMAL, 1)
        ORDER BY r.start_date DESC
    )
    INTO differentials
    FROM rounds r
    JOIN round_scores rs ON r.id = rs.round_id
    WHERE rs.account_id = account_uuid 
    AND r.is_complete = true
    GROUP BY r.id, r.start_date, r.scorecard_id, r.hole_count
    LIMIT 20;
    
    -- If no rounds, return 0
    IF differentials IS NULL OR array_length(differentials, 1) IS NULL THEN
        RETURN 0.0;
    END IF;
    
    -- Sort differentials
    SELECT ARRAY_AGG(val ORDER BY val)
    INTO sorted_differentials
    FROM unnest(differentials) AS val;
    
    rounds_to_use := array_length(sorted_differentials, 1);
    
    -- Determine how many rounds to use and how many to drop
    IF rounds_to_use <= 5 THEN
        rounds_to_drop := 0;
    ELSIF rounds_to_use <= 6 THEN
        rounds_to_drop := 1;
    ELSIF rounds_to_use <= 8 THEN
        rounds_to_drop := 2;
    ELSIF rounds_to_use <= 10 THEN
        rounds_to_drop := 3;
    ELSIF rounds_to_use <= 12 THEN
        rounds_to_drop := 4;
    ELSIF rounds_to_use <= 14 THEN
        rounds_to_drop := 5;
    ELSIF rounds_to_use <= 16 THEN
        rounds_to_drop := 6;
    ELSIF rounds_to_use <= 18 THEN
        rounds_to_drop := 7;
    ELSE
        rounds_to_drop := 8;
    END IF;
    
    -- Calculate average of best differentials
    SELECT ROUND(AVG(val), 1)
    INTO handicap
    FROM (
        SELECT val
        FROM unnest(sorted_differentials) AS val
        LIMIT (rounds_to_use - rounds_to_drop)
    ) AS best_differentials;
    
    -- Apply handicap limit (max 54.0)
    IF handicap > 54.0 THEN
        handicap := 54.0;
    END IF;
    
    RETURN COALESCE(handicap, 0.0);
END;
$$ LANGUAGE plpgsql;

-- Function to produce dashboard round leaderboards with aggregated data
CREATE OR REPLACE FUNCTION dashboard_get_round_leaderboards(
    p_top INTEGER DEFAULT 10,
    p_round_limit INTEGER DEFAULT NULL,
    p_round_id UUID DEFAULT NULL,
    p_tournament_id UUID DEFAULT NULL
)
RETURNS TABLE(
    round_id UUID,
    round_name TEXT,
    round_type TEXT,
    start_date DATE,
    start_time TIME,
    end_date DATE,
    hole_type TEXT,
    hole_count INTEGER,
    is_complete BOOLEAN,
    created_by UUID,
    participant_count INTEGER,
    active_participants INTEGER,
    completed_participants INTEGER,
    invited_participants INTEGER,
    tournament_id UUID,
    tournament_name TEXT,
    tournament_status TEXT,
    status_category TEXT,
    leaderboard JSON
) AS $$
DECLARE
    effective_limit BIGINT;
BEGIN
    effective_limit := COALESCE(p_round_limit, 9223372036854775807);

    RETURN QUERY
    WITH filtered_rounds AS (
        SELECT *
        FROM dashboard_active_rounds dar
        WHERE (p_round_id IS NULL OR dar.round_id = p_round_id)
          AND (p_tournament_id IS NULL OR dar.tournament_id = p_tournament_id)
        ORDER BY
            CASE
                WHEN dar.status_category = 'active' THEN 0
                WHEN dar.status_category = 'upcoming' THEN 1
                ELSE 2
            END,
            dar.start_date DESC,
            dar.start_time DESC NULLS LAST,
            dar.round_name ASC
        LIMIT effective_limit
    )
    SELECT
        fr.round_id,
        fr.round_name::text,
        fr.round_type::text,
        fr.start_date,
        fr.start_time,
        fr.end_date,
        fr.hole_type::text,
        fr.hole_count,
        fr.is_complete,
        fr.created_by,
        fr.participant_count::integer,
        fr.active_participants::integer,
        fr.completed_participants::integer,
        fr.invited_participants::integer,
        fr.tournament_id,
        fr.tournament_name::text,
        fr.tournament_status::text,
        fr.status_category::text,
        COALESCE(
            (
                SELECT json_agg(entry ORDER BY entry.position)
                FROM (
                    SELECT
                        drl.position,
                        drl.account_id,
                        drl.username::text,
                        drl.first_name::text,
                        drl.last_name::text,
                        drl.total_strokes,
                        drl.score_to_par,
                        drl.last_updated,
                        drl.tournament_id,
                        drl.tournament_name::text
                    FROM dashboard_round_leaderboards drl
                    WHERE drl.round_id = fr.round_id
                    ORDER BY drl.position
                    LIMIT GREATEST(p_top, 1)
                ) entry
            ),
            '[]'::json
        ) AS leaderboard
    FROM filtered_rounds fr;
END;
$$ LANGUAGE plpgsql STABLE;

-- Function to update user statistics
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

-- Function to get round difficulty rating
CREATE OR REPLACE FUNCTION get_round_difficulty(round_uuid UUID)
RETURNS VARCHAR(20) AS $$
DECLARE
    total_strokes INTEGER;
    difficulty VARCHAR(20);
BEGIN
    SELECT SUM(rs.strokes)
    INTO total_strokes
    FROM round_scores rs
    WHERE rs.round_id = round_uuid;
    
    IF total_strokes IS NULL THEN
        RETURN 'Unknown';
    END IF;
    
    IF total_strokes <= 72 THEN
        difficulty := 'Excellent';
    ELSIF total_strokes <= 80 THEN
        difficulty := 'Good';
    ELSIF total_strokes <= 90 THEN
        difficulty := 'Average';
    ELSIF total_strokes <= 100 THEN
        difficulty := 'Challenging';
    ELSE
        difficulty := 'Very Hard';
    END IF;
    
    RETURN difficulty;
END;
$$ LANGUAGE plpgsql;

-- Function to calculate round performance metrics
CREATE OR REPLACE FUNCTION calculate_round_metrics(round_uuid UUID)
RETURNS TABLE(
    total_strokes INTEGER,
    score_to_par INTEGER,
    average_strokes DECIMAL(4,2)
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        SUM(rs.strokes)::INTEGER as total_strokes,
        (SUM(rs.strokes) - COALESCE(
            -- Try to get par from scorecard first (most accurate)
            (SELECT SUM(COALESCE(h.par, 4))
             FROM scorecard_holes sh
             JOIN holes h ON h.id = sh.hole_id
             WHERE sh.scorecard_id = r.scorecard_id),
            -- Fallback to holes table using hole_number
            (SELECT SUM(COALESCE(h2.par, 4))
             FROM round_scores rs2
             LEFT JOIN holes h2 ON h2.hole_number = rs2.hole_number
             WHERE rs2.round_id = r.id
             GROUP BY rs2.round_id),
            r.hole_count * 4
        ))::INTEGER as score_to_par,
        ROUND(AVG(rs.strokes), 2) as average_strokes
    FROM rounds r
    LEFT JOIN round_scores rs ON r.id = rs.round_id
    WHERE r.id = round_uuid
    GROUP BY r.id, r.scorecard_id, r.hole_count;
END;
$$ LANGUAGE plpgsql;

-- Function to generate booking reference
CREATE OR REPLACE FUNCTION generate_booking_reference()
RETURNS TRIGGER AS $$
DECLARE
    user_prefix VARCHAR(3);
    date_suffix VARCHAR(6);
    random_suffix VARCHAR(8);
    new_booking_reference VARCHAR(20);
    counter INTEGER := 0;
BEGIN
    IF COALESCE(NULLIF(TRIM(NEW.booking_reference), ''), '') <> '' THEN
        RETURN NEW;
    END IF;

    -- Prefer username, then fall back to guest/account name initials.
    SELECT UPPER(
        LEFT(
            COALESCE(
                NULLIF(TRIM(a.username), ''),
                NULLIF(
                    REGEXP_REPLACE(
                        COALESCE(LEFT(a.first_name, 1), '') ||
                        COALESCE(LEFT(a.last_name, 2), ''),
                        '[^A-Za-z0-9]',
                        '',
                        'g'
                    ),
                    ''
                ),
                'GUE'
            ),
            3
        )
    )
    INTO user_prefix
    FROM accounts a
    WHERE a.id = NEW.account_id;

    user_prefix := COALESCE(NULLIF(user_prefix, ''), 'GUE');

    -- Get date suffix (YYMMDD format)
    date_suffix := TO_CHAR(COALESCE(NEW.booking_date, NEW.created_at, NOW()), 'YYMMDD');

    -- Generate random 8-character suffix
    random_suffix := UPPER(SUBSTRING(MD5(RANDOM()::TEXT) FROM 1 FOR 8));

    -- Combine: USER + DATE + RANDOM
    new_booking_reference := user_prefix || date_suffix || random_suffix;

    -- Ensure uniqueness (very unlikely but possible)
    WHILE EXISTS (SELECT 1 FROM tee_time_bookings t WHERE t.booking_reference = new_booking_reference) LOOP
        counter := counter + 1;
        random_suffix := UPPER(SUBSTRING(MD5((RANDOM() + counter)::TEXT) FROM 1 FOR 8));
        new_booking_reference := user_prefix || date_suffix || random_suffix;

        -- Prevent infinite loop
        IF counter > 100 THEN
            RAISE EXCEPTION 'Unable to generate unique booking reference after 100 attempts';
        END IF;
    END LOOP;

    NEW.booking_reference := new_booking_reference;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to generate round code
CREATE OR REPLACE FUNCTION generate_round_code()
RETURNS TRIGGER AS $$
DECLARE
    round_prefix VARCHAR(3);
    random_suffix VARCHAR(7);
    new_round_code VARCHAR(10);
    counter INTEGER := 0;
BEGIN
    -- Set prefix to RND
    round_prefix := 'RND';
    
    -- Generate random 7-character suffix
    random_suffix := UPPER(SUBSTRING(MD5(RANDOM()::TEXT) FROM 1 FOR 7));
    
    -- Combine: RND + RANDOM
    new_round_code := round_prefix || random_suffix;
    
    -- Ensure uniqueness (very unlikely but possible)
    WHILE EXISTS (SELECT 1 FROM rounds WHERE code = new_round_code) LOOP
        counter := counter + 1;
        random_suffix := UPPER(SUBSTRING(MD5((RANDOM() + counter)::TEXT) FROM 1 FOR 7));
        new_round_code := round_prefix || random_suffix;
        
        -- Prevent infinite loop
        IF counter > 100 THEN
            RAISE EXCEPTION 'Unable to generate unique round code after 100 attempts';
        END IF;
    END LOOP;
    
    NEW.code := new_round_code;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to update user statistics for all players in a round
CREATE OR REPLACE FUNCTION update_user_statistics_for_round()
RETURNS TRIGGER AS $$
DECLARE
    account_record RECORD;
BEGIN
    FOR account_record IN 
        SELECT DISTINCT account_id FROM round_scores WHERE round_id = NEW.id
    LOOP
        PERFORM update_user_statistics(account_record.account_id);
    END LOOP;
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to update user statistics when round scores are inserted/updated
CREATE OR REPLACE FUNCTION update_user_statistics_from_scores()
RETURNS TRIGGER AS $$
BEGIN
    PERFORM update_user_statistics(NEW.account_id);
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to generate tournament code
CREATE OR REPLACE FUNCTION generate_tournament_code()
RETURNS TRIGGER AS $$
DECLARE
    tournament_prefix VARCHAR(6);
    max_number INTEGER;
    new_tournament_code VARCHAR(50);
    counter INTEGER := 0;
BEGIN
    -- Only generate if tournament_code is NULL
    IF NEW.tournament_code IS NOT NULL THEN
        RETURN NEW;
    END IF;
    
    -- Set prefix to TOURN_
    tournament_prefix := 'TOURN_';
    
    -- Find the highest existing number
    SELECT COALESCE(
        MAX(CAST(SUBSTRING(tournament_code FROM '(\d+)$') AS INTEGER)), 0
    ) + 1
    INTO max_number
    FROM tournaments
    WHERE tournament_code ~ '^TOURN_\d+$';
    
    -- Generate code with 4-digit zero-padded number
    new_tournament_code := tournament_prefix || LPAD(max_number::TEXT, 4, '0');
    
    -- Ensure uniqueness (handle edge cases)
    WHILE EXISTS (SELECT 1 FROM tournaments WHERE tournament_code = new_tournament_code) LOOP
        counter := counter + 1;
        max_number := max_number + counter;
        new_tournament_code := tournament_prefix || LPAD(max_number::TEXT, 4, '0');
        
        -- Prevent infinite loop
        IF counter > 100 THEN
            RAISE EXCEPTION 'Unable to generate unique tournament code after 100 attempts';
        END IF;
    END LOOP;
    
    NEW.tournament_code := new_tournament_code;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to generate registration number
CREATE OR REPLACE FUNCTION generate_registration_number()
RETURNS TRIGGER AS $$
DECLARE
    registration_prefix VARCHAR(4);
    max_number INTEGER;
    new_registration_number VARCHAR(50);
    counter INTEGER := 0;
BEGIN
    -- Only generate if registration_number is NULL
    IF NEW.registration_number IS NOT NULL THEN
        RETURN NEW;
    END IF;
    
    -- Set prefix to REG_
    registration_prefix := 'REG_';
    
    -- Find the highest existing number
    SELECT COALESCE(
        MAX(CAST(SUBSTRING(registration_number FROM '(\d+)$') AS INTEGER)), 0
    ) + 1
    INTO max_number
    FROM tournament_registrations
    WHERE registration_number ~ '^REG_\d+$';
    
    -- Generate number with 5-digit zero-padded number
    new_registration_number := registration_prefix || LPAD(max_number::TEXT, 5, '0');
    
    -- Ensure uniqueness (handle edge cases)
    WHILE EXISTS (SELECT 1 FROM tournament_registrations WHERE registration_number = new_registration_number) LOOP
        counter := counter + 1;
        max_number := max_number + counter;
        new_registration_number := registration_prefix || LPAD(max_number::TEXT, 5, '0');
        
        -- Prevent infinite loop
        IF counter > 100 THEN
            RAISE EXCEPTION 'Unable to generate unique registration number after 100 attempts';
        END IF;
    END LOOP;
    
    NEW.registration_number := new_registration_number;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to calculate and update tournament results for team tournaments
CREATE OR REPLACE FUNCTION calculate_tournament_results()
RETURNS TRIGGER AS $$
DECLARE
    tournament_record RECORD;
    team_record RECORD;
    round_record RECORD;
    calc_total_score INTEGER;
    calc_total_par INTEGER;
    calc_total_score_relative_to_par INTEGER;
    calc_rounds_played INTEGER;
    team_round_score INTEGER;
    team_score_count INTEGER;
    result_id UUID;
    position_rank INTEGER;
BEGIN
    -- Only process if round was just completed
    IF NOT (OLD.is_complete = false AND NEW.is_complete = true) THEN
        RETURN NEW;
    END IF;

    -- Find all tournaments that include this round
    FOR tournament_record IN
        SELECT t.id as tournament_id, t.format
        FROM tournament_rounds tr
        INNER JOIN tournaments t ON tr.tournament_id = t.id
        WHERE tr.round_id = NEW.id
    LOOP
        -- Only calculate for team tournaments
        IF tournament_record.format NOT IN ('pair', 'team') THEN
            CONTINUE;
        END IF;

        -- Process each team in the tournament
        FOR team_record IN
            SELECT id FROM tournament_teams
            WHERE tournament_id = tournament_record.tournament_id
        LOOP
            calc_total_score := 0;
            calc_total_par := 0;
            calc_rounds_played := 0;

            -- Sum scores from all completed rounds for this team
            FOR round_record IN
                SELECT tr.round_id, r.is_complete
                FROM tournament_rounds tr
                INNER JOIN rounds r ON tr.round_id = r.id
                WHERE tr.tournament_id = tournament_record.tournament_id
            LOOP
                IF round_record.is_complete THEN
                    -- Sum all team member scores for this round
                    SELECT COALESCE(SUM(rs.strokes), 0)::INTEGER, COUNT(rs.id)::INTEGER
                    INTO team_round_score, team_score_count
                    FROM round_scores rs
                    INNER JOIN tournament_team_members ttm ON rs.account_id = ttm.account_id
                    WHERE rs.round_id = round_record.round_id
                      AND ttm.team_id = team_record.id;

                    IF team_score_count > 0 THEN
                        calc_total_score := calc_total_score + team_round_score;
                        calc_rounds_played := calc_rounds_played + 1;
                    END IF;
                END IF;
            END LOOP;

            -- Calculate total par for all holes played across all completed rounds for this team
            -- Sum par for each unique (round_id, hole_number) combination to handle multiple rounds
            -- Use scorecard data when available, fall back to holes table
            SELECT COALESCE(
                -- Try to get par from scorecard first (most accurate)
                (SELECT SUM(COALESCE(h.par, 4))
                 FROM tournament_rounds tr2
                 INNER JOIN rounds r2 ON tr2.round_id = r2.id
                 INNER JOIN scorecard_holes sh ON sh.scorecard_id = r2.scorecard_id
                 INNER JOIN holes h ON h.id = sh.hole_id
                 WHERE tr2.tournament_id = tournament_record.tournament_id
                   AND r2.is_complete = true),
                -- Fallback to holes table using hole_number
                (SELECT SUM(COALESCE(h2.par, 4))
                 FROM (
                     SELECT DISTINCT r3.id as round_id, rs2.hole_number
                     FROM tournament_rounds tr3
                     INNER JOIN rounds r3 ON tr3.round_id = r3.id
                     INNER JOIN round_scores rs2 ON r3.id = rs2.round_id
                     INNER JOIN tournament_team_members ttm2 ON rs2.account_id = ttm2.account_id
                     WHERE tr3.tournament_id = tournament_record.tournament_id
                       AND r3.is_complete = true
                       AND ttm2.team_id = team_record.id
                 ) unique_holes_rounds2
                 LEFT JOIN holes h2 ON unique_holes_rounds2.hole_number = h2.hole_number),
                0
            )::INTEGER INTO calc_total_par;

            -- Calculate score relative to par
            calc_total_score_relative_to_par := calc_total_score - calc_total_par;

            -- Only update if team has played at least one round
            IF calc_rounds_played > 0 THEN
                -- Check if result already exists
                SELECT id INTO result_id
                FROM tournament_results
                WHERE tournament_id = tournament_record.tournament_id
                  AND team_id = team_record.id;

                IF result_id IS NOT NULL THEN
                    -- Update existing result
                    UPDATE tournament_results
                    SET total_score = calc_total_score,
                        total_score_relative_to_par = calc_total_score_relative_to_par,
                        rounds_played = calc_rounds_played,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = result_id;
                ELSE
                    -- Insert new result
                    INSERT INTO tournament_results (
                        tournament_id, team_id, total_score, total_score_relative_to_par, rounds_played, status
                    ) VALUES (
                        tournament_record.tournament_id, team_record.id, calc_total_score, calc_total_score_relative_to_par, calc_rounds_played, 'completed'
                    );
                END IF;
            END IF;
        END LOOP;

        -- Recalculate positions for all teams in this tournament
        position_rank := 1;
        FOR team_record IN
            SELECT id
            FROM tournament_results
            WHERE tournament_id = tournament_record.tournament_id
            ORDER BY tournament_results.total_score ASC
        LOOP
            UPDATE tournament_results
            SET position = position_rank
            WHERE id = team_record.id;
            position_rank := position_rank + 1;
        END LOOP;
    END LOOP;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


-- Function to recalculate tee box total meters
CREATE OR REPLACE FUNCTION recalc_tee_box_meters_total(target_tee_box_id UUID)
RETURNS VOID AS $$
BEGIN
    UPDATE tee_boxes
    SET meters_total = COALESCE((
        SELECT SUM(meters)
        FROM tee_box_holes
        WHERE tee_box_id = target_tee_box_id
    ), 0)
    WHERE id = target_tee_box_id;
END;
$$ LANGUAGE plpgsql;

-- Trigger function to update tee box totals whenever hole meters change
CREATE OR REPLACE FUNCTION trg_update_tee_box_meters_total()
RETURNS TRIGGER AS $$
BEGIN
    IF (TG_OP = 'DELETE') THEN
        PERFORM recalc_tee_box_meters_total(OLD.tee_box_id);
        RETURN OLD;
    ELSIF (TG_OP = 'UPDATE') THEN
        PERFORM recalc_tee_box_meters_total(NEW.tee_box_id);
        IF NEW.tee_box_id IS DISTINCT FROM OLD.tee_box_id THEN
            PERFORM recalc_tee_box_meters_total(OLD.tee_box_id);
        END IF;
        RETURN NEW;
    ELSE
        PERFORM recalc_tee_box_meters_total(NEW.tee_box_id);
        RETURN NEW;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- Specific function for Accounts. Credentials never enter the audit trail:
-- password_hash is stripped from both snapshots (the fact that it changed is
-- kept as a boolean). Personal fields are redacted from these snapshots when
-- the account is anonymised (account_deletion repository).
CREATE OR REPLACE FUNCTION log_account_update_audit()
RETURNS TRIGGER AS $$
DECLARE
    v_secret_keys TEXT[] := ARRAY['password_hash'];
BEGIN
    IF (TG_OP = 'UPDATE') THEN
        INSERT INTO audit_logs (table_name, record_id, operation, old_data, new_data)
        VALUES (
            'accounts', OLD.id, 'UPDATE',
            to_jsonb(OLD) - v_secret_keys,
            (to_jsonb(NEW) - v_secret_keys)
                || jsonb_build_object('password_changed', OLD.password_hash IS DISTINCT FROM NEW.password_hash)
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Specific function for Memberships
CREATE OR REPLACE FUNCTION log_membership_update_audit()
RETURNS TRIGGER AS $$
BEGIN
    IF (TG_OP = 'UPDATE') THEN
        INSERT INTO audit_logs (table_name, record_id, operation, old_data, new_data)
        VALUES ('account_memberships', OLD.id, 'UPDATE', to_jsonb(OLD), to_jsonb(NEW));
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to get the next batch of TYB IDs for a specific prefix.
-- It automatically initializes the counter from existing accounts if not present.
CREATE OR REPLACE FUNCTION get_next_tybid_batch(p_prefix CHAR(1), p_count INTEGER)
RETURNS INTEGER AS $$
DECLARE
    v_last_val INTEGER;
    v_max_existing INTEGER;
BEGIN
    INSERT INTO tybid_counters (prefix, last_value)
    VALUES (p_prefix, 0)
    ON CONFLICT (prefix) DO NOTHING;

    -- Lock the counter row for this prefix so the self-heal below is
    -- consistent with any concurrent caller for the same prefix.
    SELECT last_value INTO v_last_val
    FROM tybid_counters
    WHERE prefix = p_prefix
    FOR UPDATE;

    -- Self-heal: other tybid-assignment paths (bulk import's retry-on-conflict
    -- loop, the separate generate_tybid() DB function) write accounts.tybid
    -- directly without ever advancing this counter, so it can silently fall
    -- behind and start handing out numbers that already exist, producing an
    -- accounts_tybid_key collision. Re-checking the real max on every call
    -- (not just on first bootstrap) keeps the counter from ever regressing
    -- behind reality, regardless of which path inserted the account.
    SELECT COALESCE(MAX(CAST(SUBSTRING(tybid FROM 2) AS INTEGER)), 0)
    INTO v_max_existing
    FROM accounts
    WHERE tybid ~ ('^' || p_prefix || '[0-9]+$');

    UPDATE tybid_counters
    SET last_value = GREATEST(v_last_val, v_max_existing) + p_count
    WHERE prefix = p_prefix
    RETURNING last_value INTO v_last_val;

    RETURN v_last_val;
END;
$$ LANGUAGE plpgsql;

-- Every membership row carries its person's permanent membership number
-- (accounts.membership_number). See migrations/20261011120000.sql.
CREATE OR REPLACE FUNCTION assign_account_membership_number()
RETURNS trigger AS $$
DECLARE
    v_num VARCHAR(20);
    v_tybid VARCHAR(32);
BEGIN
    -- An unpaid checkout isn't a membership: it must not make the person a
    -- member (no number on the account). Activation assigns it on payment.
    IF LOWER(COALESCE(NEW.status, '')) = 'pending' THEN
        NEW.membership_number := COALESCE(NULLIF(TRIM(NEW.membership_number), ''), 'PENDING');
        RETURN NEW;
    END IF;
    SELECT membership_number, NULLIF(BTRIM(tybid), '') INTO v_num, v_tybid
    FROM accounts WHERE id = NEW.account_id FOR UPDATE;
    IF v_num IS NULL THEN
        -- First membership linked: the account gets its number now.
        IF v_tybid IS NOT NULL AND LENGTH(v_tybid) <= 16 THEN
            v_num := 'TYB/' || v_tybid;
        ELSE
            v_num := NULLIF(TRIM(NEW.membership_number), '');
            IF v_num IS NULL OR EXISTS (
                SELECT 1 FROM accounts WHERE membership_number = v_num AND id <> NEW.account_id
            ) THEN
                LOOP
                    v_num := 'TYB' || LPAD(nextval('membership_seq')::text, 9, '0');
                    EXIT WHEN NOT EXISTS (SELECT 1 FROM accounts WHERE membership_number = v_num);
                END LOOP;
            END IF;
        END IF;
        UPDATE accounts SET membership_number = v_num WHERE id = NEW.account_id;
    END IF;
    NEW.membership_number := v_num;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Only accounts with a linked membership have a membership number: when an
-- account's last membership row goes, so does its number.
CREATE OR REPLACE FUNCTION release_membership_number_without_membership()
RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM account_memberships WHERE account_id = OLD.account_id) THEN
        UPDATE accounts SET membership_number = NULL
        WHERE id = OLD.account_id AND membership_number IS NOT NULL;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- A member's membership number is "TYB/" + their TYBID (TYB/E118). Only
-- accounts with a linked membership have one (assigned when the first
-- membership row is added, cleared when the last is removed); while they do,
-- it follows TYBID changes. A TYBID being taken away (e.g. moved to another
-- account in a membership merge) releases its number too, so the account
-- receiving it can take it.
CREATE OR REPLACE FUNCTION membership_number_from_tybid()
RETURNS trigger AS $$
BEGIN
    -- Only members have a number (assigned when a membership is linked);
    -- while they do, it follows their TYBID.
    IF NEW.membership_number IS NOT NULL
        AND NEW.tybid IS NOT NULL AND BTRIM(NEW.tybid) <> '' AND LENGTH(BTRIM(NEW.tybid)) <= 16 THEN
        NEW.membership_number := 'TYB/' || BTRIM(NEW.tybid);
    ELSIF TG_OP = 'UPDATE' AND OLD.tybid IS NOT NULL
        AND NEW.membership_number = 'TYB/' || BTRIM(OLD.tybid) THEN
        NEW.membership_number := NULL;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Membership rows carry a copy of the person's number; follow changes to it.
CREATE OR REPLACE FUNCTION sync_membership_rows_number()
RETURNS trigger AS $$
BEGIN
    IF NEW.membership_number IS NOT NULL
        AND NEW.membership_number IS DISTINCT FROM OLD.membership_number THEN
        UPDATE account_memberships
        SET membership_number = NEW.membership_number
        WHERE account_id = NEW.id
          AND membership_number IS DISTINCT FROM NEW.membership_number;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- A Membership ID never changes once issued (see migrations/20261026100000.sql).
CREATE OR REPLACE FUNCTION keep_tybid_permanent()
RETURNS trigger AS $$
BEGIN
    IF OLD.tybid IS NOT NULL AND BTRIM(OLD.tybid) <> ''
        AND NEW.tybid IS NOT NULL AND BTRIM(NEW.tybid) <> ''
        AND NEW.tybid IS DISTINCT FROM OLD.tybid
        AND COALESCE(current_setting('tyb.allow_tybid_change', true), '') <> 'on' THEN
        RAISE EXCEPTION 'Membership ID % cannot be changed to %', OLD.tybid, NEW.tybid;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Main member's membership rows mirrored onto family members / colleagues.
CREATE OR REPLACE FUNCTION mirror_membership_to_linked_members()
RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        UPDATE account_memberships
        SET membership_plan_id = NEW.membership_plan_id, status = NEW.status,
            start_date = NEW.start_date, end_date = NEW.end_date,
            renewal_date = NEW.renewal_date, updated_at = CURRENT_TIMESTAMP
        WHERE mirrored_from = NEW.id;
    END IF;
    IF LOWER(COALESCE(NEW.status, '')) <> 'pending' THEN
        INSERT INTO account_memberships (account_id, membership_plan_id, membership_number, status, start_date, end_date, renewal_date, mirrored_from)
        SELECT d.id, NEW.membership_plan_id, COALESCE(d.membership_number, 'PENDING'), NEW.status, NEW.start_date, NEW.end_date, NEW.renewal_date, NEW.id
        FROM accounts d
        WHERE d.primary_account_id = NEW.account_id
          AND NOT EXISTS (SELECT 1 FROM account_memberships m WHERE m.mirrored_from = NEW.id AND m.account_id = d.id);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
