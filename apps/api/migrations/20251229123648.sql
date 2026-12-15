-- Create index "idx_messages_conversation_id" to table: "messages"
CREATE INDEX "idx_messages_conversation_id" ON "messages" ("conversation_id");
-- Create index "idx_messages_created_at" to table: "messages"
CREATE INDEX "idx_messages_created_at" ON "messages" ("created_at" DESC);
-- Create index "idx_messages_sender_id" to table: "messages"
CREATE INDEX "idx_messages_sender_id" ON "messages" ("sender_id");
-- Create index "idx_tournament_registrations_account_id" to table: "tournament_registrations"
CREATE INDEX "idx_tournament_registrations_account_id" ON "tournament_registrations" ("account_id");
-- Create index "idx_tournament_registrations_tournament_id" to table: "tournament_registrations"
CREATE INDEX "idx_tournament_registrations_tournament_id" ON "tournament_registrations" ("tournament_id");
-- Create index "idx_account_memberships_account_id" to table: "account_memberships"
CREATE INDEX "idx_account_memberships_account_id" ON "account_memberships" ("account_id");
-- Create index "idx_account_memberships_status" to table: "account_memberships"
CREATE INDEX "idx_account_memberships_status" ON "account_memberships" ("status");
-- Create index "idx_accounts_email" to table: "accounts"
CREATE INDEX "idx_accounts_email" ON "accounts" ("email");
-- Create index "idx_accounts_first_name" to table: "accounts"
CREATE INDEX "idx_accounts_first_name" ON "accounts" ("first_name");
-- Create index "idx_accounts_last_name" to table: "accounts"
CREATE INDEX "idx_accounts_last_name" ON "accounts" ("last_name");
-- Create index "idx_accounts_username" to table: "accounts"
CREATE INDEX "idx_accounts_username" ON "accounts" ("username");
-- Create index "idx_conversations_updated_at" to table: "conversations"
CREATE INDEX "idx_conversations_updated_at" ON "conversations" ("updated_at" DESC);
-- Create index "idx_media_uploaded_by" to table: "media"
CREATE INDEX "idx_media_uploaded_by" ON "media" ("uploaded_by");
-- Create index "idx_payments_created_at" to table: "payments"
CREATE INDEX "idx_payments_created_at" ON "payments" ("created_at" DESC);
-- Create index "idx_payments_status" to table: "payments"
CREATE INDEX "idx_payments_status" ON "payments" ("status");
-- Create index "idx_account_connections_account_id" to table: "account_connections"
CREATE INDEX "idx_account_connections_account_id" ON "account_connections" ("account_id");
-- Create index "idx_account_connections_friend_id" to table: "account_connections"
CREATE INDEX "idx_account_connections_friend_id" ON "account_connections" ("friend_id");
-- Create index "idx_account_connections_status" to table: "account_connections"
CREATE INDEX "idx_account_connections_status" ON "account_connections" ("account_id", "status");
-- Create index "idx_account_gallery_account_id" to table: "account_gallery"
CREATE INDEX "idx_account_gallery_account_id" ON "account_gallery" ("account_id");
-- Modify "tournaments" table
ALTER TABLE "tournaments" ALTER COLUMN "created_by" DROP NOT NULL;
-- Modify "rounds" table
ALTER TABLE "rounds" ALTER COLUMN "created_by" DROP NOT NULL;
-- Create index "idx_rounds_created_by" to table: "rounds"
CREATE INDEX "idx_rounds_created_by" ON "rounds" ("created_by");
-- Create index "idx_rounds_start_date" to table: "rounds"
CREATE INDEX "idx_rounds_start_date" ON "rounds" ("start_date");
-- Create index "idx_rounds_status" to table: "rounds"
CREATE INDEX "idx_rounds_status" ON "rounds" ("type", "start_date");
-- Create index "idx_tee_time_bookings_account_id" to table: "tee_time_bookings"
CREATE INDEX "idx_tee_time_bookings_account_id" ON "tee_time_bookings" ("account_id");
-- Create index "idx_tee_time_bookings_date" to table: "tee_time_bookings"
CREATE INDEX "idx_tee_time_bookings_date" ON "tee_time_bookings" ("booking_date");
-- Create index "idx_tee_time_bookings_status" to table: "tee_time_bookings"
CREATE INDEX "idx_tee_time_bookings_status" ON "tee_time_bookings" ("booking_status");
-- Create index "idx_notifications_created_at" to table: "notifications"
CREATE INDEX "idx_notifications_created_at" ON "notifications" ("created_at" DESC);
-- Create index "idx_notifications_user_id" to table: "notifications"
CREATE INDEX "idx_notifications_user_id" ON "notifications" ("user_id");
-- Create index "idx_notifications_user_read" to table: "notifications"
CREATE INDEX "idx_notifications_user_read" ON "notifications" ("user_id", "is_read");
-- Modify "round_scores" table
ALTER TABLE "round_scores" DROP CONSTRAINT "round_scores_entered_by_fkey", ALTER COLUMN "entered_by" DROP NOT NULL, ADD CONSTRAINT "round_scores_entered_by_fkey" FOREIGN KEY ("entered_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL;
-- Create index "idx_round_scores_account_id" to table: "round_scores"
CREATE INDEX "idx_round_scores_account_id" ON "round_scores" ("account_id");
-- Create index "idx_round_scores_hole_number" to table: "round_scores"
CREATE INDEX "idx_round_scores_hole_number" ON "round_scores" ("round_id", "hole_number");
-- Create index "idx_round_scores_round_account" to table: "round_scores"
CREATE INDEX "idx_round_scores_round_account" ON "round_scores" ("round_id", "account_id");
-- Create index "idx_round_scores_round_id" to table: "round_scores"
CREATE INDEX "idx_round_scores_round_id" ON "round_scores" ("round_id");
