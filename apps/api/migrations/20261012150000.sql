-- Modify "verification_tokens" table: account-deletion and email-change codes are stored hashed (sha256 of "<token_type>:<id>:<code>"); otp stays NULL on those rows
ALTER TABLE "verification_tokens" ADD COLUMN "otp_hash" character varying(128) NULL;
-- Burn any live plain-text codes of those types (members just request a new code)
UPDATE "verification_tokens" SET "is_used" = true, "used_at" = CURRENT_TIMESTAMP, "updated_at" = CURRENT_TIMESTAMP
  WHERE "token_type" IN ('account_deletion', 'email_change') AND "is_used" = false AND "otp" IS NOT NULL;
UPDATE "verification_tokens" SET "otp" = NULL
  WHERE "token_type" IN ('account_deletion', 'email_change') AND "otp" IS NOT NULL;
-- Modify "club_news" table: event-update push debounce (one notice per 10 minutes; later edits flagged for the worker)
ALTER TABLE "club_news"
  ADD COLUMN "event_update_notified_at" timestamptz NULL,
  ADD COLUMN "event_update_pending" boolean NOT NULL DEFAULT false;

-- Accounts audit trail never stores credentials: password_hash is stripped
-- from both snapshots (a password_changed flag is kept instead).
CREATE OR REPLACE FUNCTION "log_account_update_audit" () RETURNS trigger LANGUAGE plpgsql AS $$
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
$$;
-- Remove password hashes already copied into the audit trail
UPDATE "audit_logs"
  SET "old_data" = "old_data" - 'password_hash', "new_data" = "new_data" - 'password_hash'
  WHERE "table_name" = 'accounts' AND ("old_data" ? 'password_hash' OR "new_data" ? 'password_hash');
