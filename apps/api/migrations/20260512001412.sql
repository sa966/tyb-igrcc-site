-- Create "round_score_audit_logs" table
CREATE TABLE "round_score_audit_logs" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "round_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "hole_number" integer NOT NULL,
  "actor_account_id" uuid NULL,
  "old_strokes" integer NULL,
  "new_strokes" integer NOT NULL,
  "old_version" integer NULL,
  "new_version" integer NOT NULL,
  "reason" text NULL,
  "metadata" jsonb NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "round_score_audit_logs_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "round_score_audit_logs_actor_account_id_fkey" FOREIGN KEY ("actor_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "round_score_audit_logs_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create index "idx_round_score_audit_round_created" to table: "round_score_audit_logs"
CREATE INDEX "idx_round_score_audit_round_created" ON "round_score_audit_logs" ("round_id", "created_at" DESC);
-- Create "round_score_events" table
CREATE TABLE "round_score_events" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "round_id" uuid NOT NULL,
  "actor_account_id" uuid NULL,
  "event_type" character varying(30) NOT NULL DEFAULT 'score_update',
  "sequence" bigserial NOT NULL,
  "payload" jsonb NOT NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "round_score_events_actor_account_id_fkey" FOREIGN KEY ("actor_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "round_score_events_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create index "idx_round_score_events_round_sequence" to table: "round_score_events"
CREATE INDEX "idx_round_score_events_round_sequence" ON "round_score_events" ("round_id", "sequence" DESC);
