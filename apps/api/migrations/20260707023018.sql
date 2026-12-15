-- Modify "tee_time_bookings" table
ALTER TABLE "tee_time_bookings" ADD COLUMN "starter_checked_in_at" timestamptz NULL, ADD COLUMN "starter_checked_in_by" uuid NULL, ADD COLUMN "starter_check_in_notes" text NULL, ADD CONSTRAINT "tee_time_bookings_starter_checked_in_by_fkey" FOREIGN KEY ("starter_checked_in_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL;
