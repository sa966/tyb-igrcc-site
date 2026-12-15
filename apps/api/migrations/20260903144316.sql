-- Create "achievements" table
CREATE TABLE "achievements" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "key" character varying(50) NOT NULL,
  "name" character varying(100) NOT NULL,
  "description" text NULL,
  "icon_name" character varying(50) NULL,
  "category" character varying(30) NULL DEFAULT 'general',
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "achievements_key_key" UNIQUE ("key")
);
-- Create "account_achievements" table
CREATE TABLE "account_achievements" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "achievement_id" uuid NOT NULL,
  "round_id" uuid NULL,
  "earned_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_achievements_account_id_achievement_id_key" UNIQUE ("account_id", "achievement_id"),
  CONSTRAINT "account_achievements_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_achievements_achievement_id_fkey" FOREIGN KEY ("achievement_id") REFERENCES "achievements" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_achievements_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE SET NULL
);
