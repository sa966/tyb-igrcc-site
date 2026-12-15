-- TYBID sign-in, first-time activation, desk-assisted contact updates and the
-- profile-completion prompt.

-- Modify "golfers" table: record when (and how) a player's handicap was
-- confirmed, and when they last snoozed the profile-completion prompt.
ALTER TABLE "golfers"
  ADD COLUMN "handicap_confirmed_at" timestamptz NULL,
  ADD COLUMN "handicap_source" character varying(20) NULL,
  ADD COLUMN "profile_prompt_snoozed_until" timestamptz NULL,
  ADD CONSTRAINT "chk_golfers_handicap_source" CHECK ((handicap_source IS NULL) OR ((handicap_source)::text = ANY ((ARRAY['self_declared'::character varying, 'staff'::character varying, 'request_approved'::character varying, 'beginner_default'::character varying])::text[])));

-- Golfers whose handicap was set by an approved change request already have
-- a staff-confirmed handicap: don't ask them again.
UPDATE "golfers" g
SET "handicap_confirmed_at" = r.reviewed_at,
    "handicap_source" = 'request_approved'
FROM (
  SELECT account_id, MAX(COALESCE(reviewed_at, updated_at, created_at)) AS reviewed_at
  FROM handicap_change_requests
  WHERE status = 'approved'
  GROUP BY account_id
) r
WHERE g.account_id = r.account_id
  AND g.handicap_confirmed_at IS NULL;

-- Create index "idx_accounts_tybid_normalized" to table: "accounts" — TYBID
-- sign-in matches case/space/slash/dash-insensitively.
CREATE INDEX "idx_accounts_tybid_normalized" ON "accounts" ((upper(regexp_replace((tybid)::text, '[[:space:]/-]+'::text, ''::text, 'g'::text)))) WHERE (tybid IS NOT NULL);

-- Create "account_activations" table: one row per "activate with your TYBID"
-- request (also for unknown TYBIDs, so responses look identical and the rows
-- double as per-TYBID / per-IP / per-device rate-limit counters).
CREATE TABLE "account_activations" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NULL,
  "tybid_normalized" character varying(40) NOT NULL,
  "channel" character varying(10) NULL,
  "destination" character varying(255) NULL,
  "code_hash" character varying(128) NULL,
  "attempts" integer NOT NULL DEFAULT 0,
  "expires_at" timestamptz NOT NULL,
  "verified_at" timestamptz NULL,
  "activation_token_hash" character varying(128) NULL,
  "token_expires_at" timestamptz NULL,
  "completed_at" timestamptz NULL,
  "ip_address" character varying(64) NULL,
  "device_id" character varying(128) NULL,
  "initiated_by" uuid NULL,
  "created_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_activations_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_activations_initiated_by_fkey" FOREIGN KEY ("initiated_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL
);
CREATE INDEX "idx_account_activations_tybid_created" ON "account_activations" ("tybid_normalized", "created_at" DESC);
CREATE INDEX "idx_account_activations_ip_created" ON "account_activations" ("ip_address", "created_at" DESC);
CREATE INDEX "idx_account_activations_device_created" ON "account_activations" ("device_id", "created_at" DESC);
CREATE UNIQUE INDEX "account_activations_token_hash_key" ON "account_activations" ("activation_token_hash") WHERE (activation_token_hash IS NOT NULL);

-- Create "account_contact_audit" table: every email/phone change made on a
-- member's behalf (desk-assisted) or by the member, with who and why.
CREATE TABLE "account_contact_audit" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "field" character varying(20) NOT NULL,
  "old_value" character varying(255) NULL,
  "new_value" character varying(255) NULL,
  "changed_by" uuid NULL,
  "reason" text NOT NULL,
  "created_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_contact_audit_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_contact_audit_changed_by_fkey" FOREIGN KEY ("changed_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "chk_account_contact_audit_field" CHECK ((field)::text = ANY ((ARRAY['email'::character varying, 'phone_number'::character varying])::text[]))
);
CREATE INDEX "idx_account_contact_audit_account_created" ON "account_contact_audit" ("account_id", "created_at" DESC);
