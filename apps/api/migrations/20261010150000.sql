-- Modify "account_achievements" table: unguessable public share code per earned achievement
ALTER TABLE "account_achievements" ADD COLUMN "share_code" character varying(16) NULL;
-- Backfill existing earned achievements (10 hex chars from a random UUID)
UPDATE "account_achievements" SET "share_code" = upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 10)) WHERE "share_code" IS NULL;
-- Create index "account_achievements_share_code_key" to table: "account_achievements"
CREATE UNIQUE INDEX "account_achievements_share_code_key" ON "account_achievements" ("share_code");
