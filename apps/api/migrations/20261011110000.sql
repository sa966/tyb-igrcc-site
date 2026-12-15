-- Detach duplicate open rounds from a tee-time booking before enforcing one open round per booking: keep the open round with the most scores (newest on a tie) and unlink the rest (no is_complete flip, so no stats/results triggers fire)
UPDATE "rounds" SET "tee_time_booking_id" = NULL WHERE "id" IN (SELECT d."id" FROM (SELECT r."id", ROW_NUMBER() OVER (PARTITION BY r."tee_time_booking_id" ORDER BY (SELECT COUNT(*) FROM "round_scores" rs WHERE rs."round_id" = r."id") DESC, r."created_at" DESC, r."id" DESC) AS rn FROM "rounds" r WHERE r."is_complete" = false AND r."tee_time_booking_id" IS NOT NULL) d WHERE d.rn > 1);
-- Create index "idx_rounds_one_open_per_booking" to table: "rounds"
CREATE UNIQUE INDEX "idx_rounds_one_open_per_booking" ON "rounds" ("tee_time_booking_id") WHERE ((is_complete = false) AND (tee_time_booking_id IS NOT NULL));
-- Modify "tournaments" table: separate member / non-member entry fees (NULL falls back to entry_fee)
ALTER TABLE "tournaments" ADD COLUMN "entry_fee_member" numeric(10,2) NULL, ADD COLUMN "entry_fee_non_member" numeric(10,2) NULL;
-- Modify "tournament_registrations" table: playing handicap frozen at registration (handicap_at_registration x handicap_allowance)
ALTER TABLE "tournament_registrations" ADD COLUMN "playing_handicap" integer NULL;
