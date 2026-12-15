-- Create "tee_time_booking_players" table
CREATE TABLE "tee_time_booking_players" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "booking_id" uuid NOT NULL,
  "account_id" uuid NULL,
  "is_primary" boolean NOT NULL DEFAULT false,
  "guest_name" character varying(200) NULL,
  "guest_email" character varying(255) NULL,
  "position" integer NOT NULL DEFAULT 1,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tee_time_booking_players_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "tee_time_booking_players_booking_id_fkey" FOREIGN KEY ("booking_id") REFERENCES "tee_time_bookings" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create index "idx_tee_time_booking_players_account_id" to table: "tee_time_booking_players"
CREATE INDEX "idx_tee_time_booking_players_account_id" ON "tee_time_booking_players" ("account_id");
-- Create index "idx_tee_time_booking_players_booking_id" to table: "tee_time_booking_players"
CREATE INDEX "idx_tee_time_booking_players_booking_id" ON "tee_time_booking_players" ("booking_id");
