-- Modify "rounds" table
ALTER TABLE "rounds" ADD COLUMN "tee_time_booking_id" uuid NULL, ADD CONSTRAINT "rounds_tee_time_booking_id_fkey" FOREIGN KEY ("tee_time_booking_id") REFERENCES "tee_time_bookings" ("id") ON UPDATE NO ACTION ON DELETE SET NULL;
-- Create index "idx_rounds_tee_time_booking_id" to table: "rounds"
CREATE INDEX "idx_rounds_tee_time_booking_id" ON "rounds" ("tee_time_booking_id");
