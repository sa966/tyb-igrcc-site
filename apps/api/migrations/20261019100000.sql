-- Roles for the admin console: each role grants view or manage on admin
-- resources (pages + their endpoints). Admin accounts always have every
-- resource; other console accounts use their role, or the built-in role
-- for their account type (staff/dev -> staff, marshal -> marshal).
CREATE TABLE "roles" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "key" character varying(64) NOT NULL,
  "name" character varying(100) NOT NULL,
  "description" text NULL,
  "is_system" boolean NOT NULL DEFAULT false,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "roles_key_key" UNIQUE ("key")
);
CREATE TABLE "role_permissions" (
  "role_id" uuid NOT NULL,
  "resource" character varying(64) NOT NULL,
  "level" character varying(16) NOT NULL,
  PRIMARY KEY ("role_id", "resource"),
  CONSTRAINT "role_permissions_role_id_fkey" FOREIGN KEY ("role_id") REFERENCES "roles" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "role_permissions_level_check" CHECK ((level)::text = ANY ((ARRAY['view'::character varying, 'manage'::character varying])::text[]))
);
ALTER TABLE "accounts" ADD COLUMN "role_id" uuid NULL, ADD CONSTRAINT "accounts_role_id_fkey" FOREIGN KEY ("role_id") REFERENCES "roles" ("id") ON UPDATE NO ACTION ON DELETE SET NULL;
CREATE INDEX "idx_accounts_role_id" ON "accounts" ("role_id");
-- Built-in roles = what staff and marshals can use in the console today.
INSERT INTO "roles" ("key", "name", "description", "is_system") VALUES
  ('staff', 'Staff', 'Default for staff accounts', true),
  ('marshal', 'Marshal', 'Default for marshal accounts', true);
INSERT INTO "role_permissions" ("role_id", "resource", "level")
SELECT r."id", p."resource", p."level" FROM "roles" r
JOIN (VALUES
  ('staff', 'memberships', 'manage'), ('staff', 'accounts', 'manage'), ('staff', 'payments', 'manage'),
  ('staff', 'broadcasts', 'manage'), ('staff', 'club_news', 'manage'), ('staff', 'notification_templates', 'manage'),
  ('staff', 'handicap_requests', 'manage'), ('staff', 'support', 'manage'), ('staff', 'account_deletions', 'manage'),
  ('staff', 'legal_pages', 'manage'), ('staff', 'tee_times', 'manage'), ('staff', 'starter', 'manage'),
  ('marshal', 'marshal', 'manage'), ('marshal', 'rounds', 'view'), ('marshal', 'tournaments', 'view'),
  ('marshal', 'scorecards', 'view')
) AS p("role", "resource", "level") ON p."role" = r."key";
