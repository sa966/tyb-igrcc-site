-- Membership rules (client-approved):
--   * one permanent membership number per person, stored on accounts;
--   * an opaque public id per person so public pages never expose the TYBID;
--   * a NEW account_memberships row per paid calendar year, so an abandoned
--     (pending) or cancelled attempt must not block a real one for the same
--     plan and period.

-- Modify "accounts" table: permanent membership number + public id
ALTER TABLE "accounts" ADD COLUMN "membership_number" character varying(20) NULL, ADD COLUMN "public_id" uuid NOT NULL DEFAULT gen_random_uuid();

-- Create "membership_number_reassignments" table: every number the backfill
-- (or a later account merge) changed, so staff can review and tell members
CREATE TABLE "membership_number_reassignments" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "old_membership_number" character varying(20) NULL,
  "new_membership_number" character varying(20) NOT NULL,
  "conflicting_account_id" uuid NULL,
  "reason" character varying(30) NOT NULL,
  "needs_review" boolean NOT NULL DEFAULT false,
  "reviewed_at" timestamptz NULL,
  "reviewed_by" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "membership_number_reassignments_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "membership_number_reassignments_conflicting_account_id_fkey" FOREIGN KEY ("conflicting_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "membership_number_reassignments_reviewed_by_fkey" FOREIGN KEY ("reviewed_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL
);
-- Create index "idx_membership_number_reassignments_account_id" to table: "membership_number_reassignments"
CREATE INDEX "idx_membership_number_reassignments_account_id" ON "membership_number_reassignments" ("account_id");

CREATE SEQUENCE IF NOT EXISTS membership_seq;

-- Backfill accounts.membership_number.
--   1. Each person's candidate = the number on their most recent membership row.
--   2. If different people share a candidate, the earliest-joined person
--      (first membership start, then account creation) keeps it; the others
--      get a new number from the existing generator format (TYB + 9 digits)
--      and are logged with needs_review = true.
--   3. People with membership rows but no usable number get a new number.
--   4. Every membership row is set to its person's number; any different
--      number a person had on older rows is logged (reason unified_history).
DO $$
DECLARE
    r RECORD;
    v_new character varying(20);
    v_max bigint;
BEGIN
    -- Keep the generator ahead of numbers it already issued.
    SELECT COALESCE(MAX(SUBSTRING(membership_number FROM 4)::bigint), 0)
    INTO v_max
    FROM account_memberships
    WHERE membership_number ~ '^TYB[0-9]{9}$';
    IF v_max > 0 THEN
        PERFORM setval('membership_seq', GREATEST(v_max, (SELECT last_value FROM membership_seq)));
    END IF;

    CREATE TEMP TABLE _mn_rank AS
    SELECT c.account_id,
           c.num,
           ROW_NUMBER() OVER (
               PARTITION BY c.num
               ORDER BY j.first_start NULLS LAST, a.created_at NULLS LAST, a.id
           ) AS rn
    FROM (
        SELECT DISTINCT ON (am.account_id)
               am.account_id,
               TRIM(am.membership_number) AS num
        FROM account_memberships am
        WHERE NULLIF(TRIM(am.membership_number), '') IS NOT NULL
        ORDER BY am.account_id, am.end_date DESC, am.start_date DESC, am.created_at DESC NULLS LAST
    ) c
    JOIN accounts a ON a.id = c.account_id
    LEFT JOIN (
        SELECT account_id, MIN(start_date) AS first_start
        FROM account_memberships
        GROUP BY account_id
    ) j ON j.account_id = c.account_id;

    UPDATE accounts a
    SET membership_number = k.num
    FROM _mn_rank k
    WHERE k.account_id = a.id AND k.rn = 1;

    FOR r IN
        SELECT k.account_id, k.num, w.account_id AS winner
        FROM _mn_rank k
        JOIN _mn_rank w ON w.num = k.num AND w.rn = 1
        WHERE k.rn > 1
        ORDER BY k.num, k.rn
    LOOP
        LOOP
            v_new := 'TYB' || LPAD(nextval('membership_seq')::text, 9, '0');
            EXIT WHEN NOT EXISTS (SELECT 1 FROM accounts WHERE membership_number = v_new)
                  AND NOT EXISTS (SELECT 1 FROM account_memberships WHERE membership_number = v_new);
        END LOOP;
        UPDATE accounts SET membership_number = v_new WHERE id = r.account_id;
        INSERT INTO membership_number_reassignments
            (account_id, old_membership_number, new_membership_number, conflicting_account_id, reason, needs_review)
        VALUES (r.account_id, r.num, v_new, r.winner, 'duplicate_number', true);
    END LOOP;

    FOR r IN
        SELECT DISTINCT am.account_id
        FROM account_memberships am
        JOIN accounts a ON a.id = am.account_id
        WHERE a.membership_number IS NULL
    LOOP
        LOOP
            v_new := 'TYB' || LPAD(nextval('membership_seq')::text, 9, '0');
            EXIT WHEN NOT EXISTS (SELECT 1 FROM accounts WHERE membership_number = v_new)
                  AND NOT EXISTS (SELECT 1 FROM account_memberships WHERE membership_number = v_new);
        END LOOP;
        UPDATE accounts SET membership_number = v_new WHERE id = r.account_id;
        INSERT INTO membership_number_reassignments
            (account_id, old_membership_number, new_membership_number, reason, needs_review)
        VALUES (r.account_id, NULL, v_new, 'missing_number', false);
    END LOOP;

    INSERT INTO membership_number_reassignments
        (account_id, old_membership_number, new_membership_number, reason, needs_review)
    SELECT DISTINCT am.account_id, TRIM(am.membership_number), a.membership_number, 'unified_history', false
    FROM account_memberships am
    JOIN accounts a ON a.id = am.account_id
    WHERE NULLIF(TRIM(am.membership_number), '') IS NOT NULL
      AND TRIM(am.membership_number) <> a.membership_number
      AND NOT EXISTS (
          SELECT 1 FROM membership_number_reassignments x
          WHERE x.account_id = am.account_id
            AND x.old_membership_number = TRIM(am.membership_number)
      );

    UPDATE account_memberships am
    SET membership_number = a.membership_number
    FROM accounts a
    WHERE a.id = am.account_id
      AND am.membership_number IS DISTINCT FROM a.membership_number;

    DROP TABLE _mn_rank;
END $$;

-- Modify "accounts" table
ALTER TABLE "accounts" ADD CONSTRAINT "accounts_membership_number_key" UNIQUE ("membership_number"), ADD CONSTRAINT "accounts_public_id_key" UNIQUE ("public_id");

-- Modify "account_memberships" table: the (account, plan, period) uniqueness
-- now ignores pending checkouts and cancelled rows, so a new paid year is
-- always a new row and an abandoned attempt never blocks it.
DO $$
DECLARE
    v_name text;
BEGIN
    SELECT con.conname INTO v_name
    FROM pg_constraint con
    WHERE con.conrelid = 'account_memberships'::regclass
      AND con.contype = 'u'
      AND (
          SELECT array_agg(att.attname::text ORDER BY att.attname)
          FROM unnest(con.conkey) AS k(attnum)
          JOIN pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = k.attnum
      ) = ARRAY['account_id', 'end_date', 'membership_plan_id', 'start_date'];
    IF v_name IS NOT NULL THEN
        EXECUTE format('ALTER TABLE account_memberships DROP CONSTRAINT %I', v_name);
    END IF;
END $$;
-- Create index "idx_account_memberships_period_unique" to table: "account_memberships"
CREATE UNIQUE INDEX "idx_account_memberships_period_unique" ON "account_memberships" ("account_id", "membership_plan_id", "start_date", "end_date") WHERE (lower((COALESCE(status, ''::character varying))::text) <> ALL (ARRAY['pending'::text, 'cancelled'::text]));

-- Every membership row carries its person's permanent number. Any insert
-- path (app code, bulk import, manual SQL) goes through this: the account's
-- number wins; a person without one adopts the inserted number if nobody else
-- holds it, otherwise gets a newly generated one.
CREATE OR REPLACE FUNCTION "assign_account_membership_number" () RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_num character varying(20);
BEGIN
    SELECT membership_number INTO v_num FROM accounts WHERE id = NEW.account_id FOR UPDATE;
    IF v_num IS NULL THEN
        v_num := NULLIF(TRIM(NEW.membership_number), '');
        IF v_num IS NULL OR EXISTS (
            SELECT 1 FROM accounts WHERE membership_number = v_num AND id <> NEW.account_id
        ) THEN
            LOOP
                v_num := 'TYB' || LPAD(nextval('membership_seq')::text, 9, '0');
                EXIT WHEN NOT EXISTS (SELECT 1 FROM accounts WHERE membership_number = v_num);
            END LOOP;
        END IF;
        UPDATE accounts SET membership_number = v_num WHERE id = NEW.account_id;
    END IF;
    NEW.membership_number := v_num;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS "trg_account_memberships_membership_number" ON "account_memberships";
CREATE TRIGGER "trg_account_memberships_membership_number" BEFORE INSERT ON "account_memberships" FOR EACH ROW EXECUTE FUNCTION "assign_account_membership_number"();
