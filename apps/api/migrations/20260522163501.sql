-- Create "tournament_registration_roles" table
CREATE TABLE "tournament_registration_roles" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "registration_id" uuid NOT NULL,
  "tournament_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "role" character varying(30) NOT NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_registration_roles_registration_id_role_key" UNIQUE ("registration_id", "role"),
  CONSTRAINT "tournament_registration_roles_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_registration_roles_registration_id_fkey" FOREIGN KEY ("registration_id") REFERENCES "tournament_registrations" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_registration_roles_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_registration_roles_role_check" CHECK ((role)::text = ANY ((ARRAY['player'::character varying, 'marshal'::character varying, 'official'::character varying, 'spectator'::character varying])::text[]))
);
-- Create index "idx_tournament_registration_roles_registration" to table: "tournament_registration_roles"
CREATE INDEX "idx_tournament_registration_roles_registration" ON "tournament_registration_roles" ("registration_id");
-- Create index "idx_tournament_registration_roles_tournament_account" to table: "tournament_registration_roles"
CREATE INDEX "idx_tournament_registration_roles_tournament_account" ON "tournament_registration_roles" ("tournament_id", "account_id", "role");
