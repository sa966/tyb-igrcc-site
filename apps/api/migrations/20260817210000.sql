-- Modify "get_next_tybid_batch" function
CREATE OR REPLACE FUNCTION "get_next_tybid_batch" ("p_prefix" character, "p_count" integer) RETURNS integer LANGUAGE plpgsql AS $$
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
$$;
