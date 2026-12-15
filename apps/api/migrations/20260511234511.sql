-- Modify "round_scores" table
ALTER TABLE "round_scores" ADD COLUMN "score_version" integer NOT NULL DEFAULT 1;
-- Modify "tournament_scorer_permissions" table
ALTER TABLE "tournament_scorer_permissions" ADD CONSTRAINT "scorer_status_check" CHECK ((status)::text = ANY ((ARRAY['requested'::character varying, 'approved'::character varying, 'revoked'::character varying])::text[])), ADD COLUMN "status" character varying(20) NULL DEFAULT 'requested';
-- Create index "idx_tournament_scorer_permissions_status" to table: "tournament_scorer_permissions"
CREATE INDEX "idx_tournament_scorer_permissions_status" ON "tournament_scorer_permissions" ("tournament_id", "account_id", "status");
-- Create "tournament_score_audit_logs" table
CREATE TABLE "tournament_score_audit_logs" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tournament_id" uuid NOT NULL,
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
  CONSTRAINT "tournament_score_audit_logs_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_score_audit_logs_actor_account_id_fkey" FOREIGN KEY ("actor_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "tournament_score_audit_logs_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_score_audit_logs_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create index "idx_tournament_score_audit_tournament_round" to table: "tournament_score_audit_logs"
CREATE INDEX "idx_tournament_score_audit_tournament_round" ON "tournament_score_audit_logs" ("tournament_id", "round_id", "created_at" DESC);
-- Create "tournament_score_events" table
CREATE TABLE "tournament_score_events" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tournament_id" uuid NOT NULL,
  "round_id" uuid NOT NULL,
  "actor_account_id" uuid NULL,
  "event_type" character varying(30) NOT NULL DEFAULT 'score_update',
  "sequence" bigserial NOT NULL,
  "payload" jsonb NOT NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_score_events_actor_account_id_fkey" FOREIGN KEY ("actor_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "tournament_score_events_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_score_events_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create index "idx_tournament_score_events_round" to table: "tournament_score_events"
CREATE INDEX "idx_tournament_score_events_round" ON "tournament_score_events" ("round_id", "sequence" DESC);
-- Create index "idx_tournament_score_events_tournament_sequence" to table: "tournament_score_events"
CREATE INDEX "idx_tournament_score_events_tournament_sequence" ON "tournament_score_events" ("tournament_id", "sequence" DESC);
