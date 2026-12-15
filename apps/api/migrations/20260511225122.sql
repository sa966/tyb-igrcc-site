-- Modify "tournament_registrations" table
ALTER TABLE "tournament_registrations" ADD COLUMN "registration_role" character varying(30) NULL DEFAULT 'player';
-- Create "tournament_scorer_permissions" table
CREATE TABLE "tournament_scorer_permissions" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tournament_id" uuid NOT NULL,
  "registration_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "scope_type" character varying(20) NOT NULL,
  "team_id" uuid NULL,
  "player_account_id" uuid NULL,
  "is_active" boolean NULL DEFAULT true,
  "approved_by" uuid NULL,
  "approved_at" timestamptz NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_scorer_permissions_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_scorer_permissions_approved_by_fkey" FOREIGN KEY ("approved_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "tournament_scorer_permissions_player_account_id_fkey" FOREIGN KEY ("player_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_scorer_permissions_registration_id_fkey" FOREIGN KEY ("registration_id") REFERENCES "tournament_registrations" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_scorer_permissions_team_id_fkey" FOREIGN KEY ("team_id") REFERENCES "tournament_teams" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_scorer_permissions_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "scorer_scope_target_check" CHECK ((((scope_type)::text = 'tournament'::text) AND (team_id IS NULL) AND (player_account_id IS NULL)) OR (((scope_type)::text = 'team'::text) AND (team_id IS NOT NULL) AND (player_account_id IS NULL)) OR (((scope_type)::text = 'player'::text) AND (team_id IS NULL) AND (player_account_id IS NOT NULL))),
  CONSTRAINT "scorer_scope_type_check" CHECK ((scope_type)::text = ANY ((ARRAY['tournament'::character varying, 'team'::character varying, 'player'::character varying])::text[]))
);
-- Create index "idx_tournament_scorer_permissions_registration" to table: "tournament_scorer_permissions"
CREATE INDEX "idx_tournament_scorer_permissions_registration" ON "tournament_scorer_permissions" ("registration_id");
-- Create index "idx_tournament_scorer_permissions_tournament_account" to table: "tournament_scorer_permissions"
CREATE INDEX "idx_tournament_scorer_permissions_tournament_account" ON "tournament_scorer_permissions" ("tournament_id", "account_id");
