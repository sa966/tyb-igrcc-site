-- Create "amenities" table
CREATE TABLE "amenities" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(100) NOT NULL,
  "description" text NULL,
  "category" character varying(50) NOT NULL,
  "is_active" boolean NULL DEFAULT true,
  "is_available" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id")
);
-- Create "settings" table
CREATE TABLE "settings" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "entity_type" character varying(50) NULL DEFAULT 'system',
  "entity_id" uuid NULL,
  "category" character varying(50) NULL DEFAULT 'general',
  "setting_key" character varying(100) NOT NULL,
  "setting_value" jsonb NULL,
  "description" text NULL,
  "is_public" boolean NULL DEFAULT false,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "settings_unique_scope" UNIQUE ("entity_type", "entity_id", "setting_key")
);
-- Create "features" table
CREATE TABLE "features" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(100) NOT NULL,
  "description" text NULL,
  "category" character varying(50) NOT NULL,
  "is_active" boolean NULL DEFAULT true,
  "is_available" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id")
);
-- Create "clubs" table
CREATE TABLE "clubs" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NOT NULL,
  "description" text NULL,
  "location" character varying(255) NULL,
  "website_url" character varying(255) NULL,
  "contact_email" character varying(255) NULL,
  "contact_phone" character varying(50) NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id")
);
-- Create "accounts" table
CREATE TABLE "accounts" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "title" character varying(100) NULL,
  "first_name" character varying(100) NOT NULL,
  "middle_name" character varying(100) NULL,
  "last_name" character varying(100) NOT NULL,
  "gender" character varying(10) NULL,
  "date_of_birth" date NULL,
  "profile_image_url" text NULL,
  "email" character varying(255) NULL,
  "username" character varying(50) NULL,
  "password_hash" character varying(255) NULL,
  "phone_number" character varying(50) NULL,
  "account_type" character varying(20) NULL DEFAULT 'golfer',
  "address" jsonb NULL,
  "is_active" boolean NULL DEFAULT true,
  "is_verified" boolean NULL DEFAULT false,
  "is_guest" boolean NULL DEFAULT false,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "accounts_email_key" UNIQUE ("email"),
  CONSTRAINT "accounts_phone_number_key" UNIQUE ("phone_number"),
  CONSTRAINT "accounts_username_key" UNIQUE ("username")
);
-- Create "account_connections" table
CREATE TABLE "account_connections" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "friend_id" uuid NOT NULL,
  "status" character varying(20) NULL DEFAULT 'pending',
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_connections_account_id_friend_id_key" UNIQUE ("account_id", "friend_id"),
  CONSTRAINT "account_connections_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_connections_friend_id_fkey" FOREIGN KEY ("friend_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_connections_check" CHECK (account_id <> friend_id)
);
-- Create "media" table
CREATE TABLE "media" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "file_name" character varying(255) NOT NULL,
  "file_url" character varying(500) NOT NULL,
  "thumbnail_url" character varying(500) NULL,
  "alt_text" character varying(255) NULL,
  "caption" text NULL,
  "media_type" character varying(50) NULL DEFAULT 'photo',
  "file_size_bytes" bigint NULL,
  "file_format" character varying(10) NULL,
  "mime_type" character varying(100) NULL,
  "storage_provider" character varying(50) NULL DEFAULT 'minio',
  "checksum" character varying(64) NULL,
  "is_active" boolean NULL DEFAULT true,
  "uploaded_by" uuid NULL,
  "uploaded_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "media_uploaded_by_fkey" FOREIGN KEY ("uploaded_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION
);
-- Create "account_gallery" table
CREATE TABLE "account_gallery" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "media_id" uuid NOT NULL,
  "album_name" character varying(100) NULL,
  "is_public" boolean NULL DEFAULT false,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_gallery_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_gallery_media_id_fkey" FOREIGN KEY ("media_id") REFERENCES "media" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "membership_plans" table
CREATE TABLE "membership_plans" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "membership_type" character varying(50) NOT NULL,
  "plan_name" character varying(100) NOT NULL,
  "duration_months" integer NOT NULL,
  "description" text NULL,
  "base_price" numeric(10,2) NOT NULL,
  "recurring_fee" numeric(10,2) NULL,
  "discount_percentage" numeric(5,2) NULL DEFAULT 0.00,
  "final_price" numeric(10,2) NULL,
  "benefits" jsonb NULL,
  "restrictions" jsonb NULL,
  "paystack_plan_code" character varying(100) NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id")
);
-- Create "payment_gateways" table
CREATE TABLE "payment_gateways" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(100) NOT NULL,
  "description" text NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id")
);
-- Create "payment_types" table
CREATE TABLE "payment_types" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(100) NOT NULL,
  "code" character varying(50) NOT NULL,
  "description" text NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "payment_types_code_key" UNIQUE ("code"),
  CONSTRAINT "payment_types_name_key" UNIQUE ("name")
);
-- Create "payments" table
CREATE TABLE "payments" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "reference" character varying(100) NOT NULL,
  "gateway_id" uuid NOT NULL,
  "amount" numeric(10,2) NOT NULL,
  "currency" character varying(3) NULL DEFAULT 'NGN',
  "status" character varying(20) NULL DEFAULT 'pending',
  "method" character varying(50) NULL,
  "payment_type_id" uuid NULL,
  "is_manual" boolean NULL DEFAULT false,
  "gateway_transaction_id" character varying(255) NULL,
  "gateway_response" jsonb NULL,
  "authorization_url" text NULL,
  "access_code" character varying(100) NULL,
  "paid_at" timestamptz NULL,
  "metadata" jsonb NULL,
  "notes" text NULL,
  "qr_code" text NULL,
  "created_by" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "payments_reference_key" UNIQUE ("reference"),
  CONSTRAINT "payments_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "payments_gateway_id_fkey" FOREIGN KEY ("gateway_id") REFERENCES "payment_gateways" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "payments_payment_type_id_fkey" FOREIGN KEY ("payment_type_id") REFERENCES "payment_types" ("id") ON UPDATE NO ACTION ON DELETE SET NULL
);
-- Create "account_membership_history" table
CREATE TABLE "account_membership_history" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "membership_plan_id" uuid NOT NULL,
  "membership_number" character varying(20) NULL,
  "status" character varying(20) NULL DEFAULT 'active',
  "start_date" date NOT NULL,
  "end_date" date NOT NULL,
  "renewal_date" date NULL,
  "auto_renewal" boolean NULL DEFAULT false,
  "form_url" text NULL,
  "payment_id" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_membership_history_account_id_membership_plan_id_st_key" UNIQUE ("account_id", "membership_plan_id", "start_date", "end_date"),
  CONSTRAINT "account_membership_history_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_membership_history_membership_plan_id_fkey" FOREIGN KEY ("membership_plan_id") REFERENCES "membership_plans" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_membership_history_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION
);
-- Create "account_memberships" table
CREATE TABLE "account_memberships" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "membership_plan_id" uuid NOT NULL,
  "membership_number" character varying(20) NOT NULL,
  "status" character varying(20) NULL DEFAULT 'active',
  "start_date" date NOT NULL,
  "end_date" date NOT NULL,
  "renewal_date" date NULL,
  "auto_renewal" boolean NULL DEFAULT false,
  "form_url" text NULL,
  "payment_id" uuid NULL,
  "paystack_subscription_code" character varying(100) NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_memberships_account_id_membership_plan_id_key" UNIQUE ("account_id", "membership_plan_id"),
  CONSTRAINT "account_memberships_membership_number_key" UNIQUE ("membership_number"),
  CONSTRAINT "account_memberships_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_memberships_membership_plan_id_fkey" FOREIGN KEY ("membership_plan_id") REFERENCES "membership_plans" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "account_memberships_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION
);
-- Create "account_statistics" table
CREATE TABLE "account_statistics" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "total_rounds" integer NULL DEFAULT 0,
  "average_score" numeric(5,2) NULL,
  "best_score" integer NULL,
  "worst_score" integer NULL,
  "total_condors" integer NULL DEFAULT 0,
  "total_albatrosses" integer NULL DEFAULT 0,
  "total_eagles" integer NULL DEFAULT 0,
  "total_birdies" integer NULL DEFAULT 0,
  "total_pars" integer NULL DEFAULT 0,
  "total_bogeys" integer NULL DEFAULT 0,
  "total_double_bogeys" integer NULL DEFAULT 0,
  "total_triple_bogeys" integer NULL DEFAULT 0,
  "last_updated" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_statistics_account_id_key" UNIQUE ("account_id"),
  CONSTRAINT "account_statistics_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "conversations" table
CREATE TABLE "conversations" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NULL,
  "description" text NULL,
  "type" character varying(20) NOT NULL DEFAULT 'direct',
  "type_id" uuid NULL,
  "created_by" uuid NOT NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "conversations_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION
);
-- Create "conversation_participants" table
CREATE TABLE "conversation_participants" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "conversation_id" uuid NOT NULL,
  "user_id" uuid NOT NULL,
  "role" character varying(20) NULL DEFAULT 'member',
  "joined_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "last_read_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "conversation_participants_conversation_id_user_id_key" UNIQUE ("conversation_id", "user_id"),
  CONSTRAINT "conversation_participants_conversation_id_fkey" FOREIGN KEY ("conversation_id") REFERENCES "conversations" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "conversation_participants_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "equipment" table
CREATE TABLE "equipment" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "name" character varying(255) NOT NULL,
  "type" character varying(50) NOT NULL,
  "brand" character varying(100) NULL,
  "model" character varying(100) NULL,
  "specifications" jsonb NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "equipment_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "gallery" table
CREATE TABLE "gallery" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "media_id" uuid NOT NULL,
  "category" character varying(50) NULL DEFAULT 'general',
  "tags" jsonb NULL,
  "is_primary" boolean NULL DEFAULT false,
  "is_featured" boolean NULL DEFAULT false,
  "priority" integer NULL DEFAULT 0,
  "is_public" boolean NULL DEFAULT true,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "gallery_media_id_fkey" FOREIGN KEY ("media_id") REFERENCES "media" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "golfers" table
CREATE TABLE "golfers" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "handicap" numeric(4,1) NULL DEFAULT 0.0,
  "club_id" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "golfers_account_id_key" UNIQUE ("account_id"),
  CONSTRAINT "golfers_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "leaderboards" table
CREATE TABLE "leaderboards" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NOT NULL,
  "description" text NULL,
  "type" character varying(50) NULL DEFAULT 'global',
  "type_id" uuid NULL,
  "start_date" date NULL,
  "end_date" date NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id")
);
-- Create "leaderboard_entries" table
CREATE TABLE "leaderboard_entries" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "leaderboard_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "score" integer NOT NULL,
  "position" integer NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "leaderboard_entries_leaderboard_id_account_id_key" UNIQUE ("leaderboard_id", "account_id"),
  CONSTRAINT "leaderboard_entries_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "leaderboard_entries_leaderboard_id_fkey" FOREIGN KEY ("leaderboard_id") REFERENCES "leaderboards" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "messages" table
CREATE TABLE "messages" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "conversation_id" uuid NOT NULL,
  "sender_id" uuid NOT NULL,
  "content" text NOT NULL,
  "message_type" character varying(20) NULL DEFAULT 'text',
  "metadata" jsonb NULL,
  "reply_to_id" uuid NULL,
  "is_edited" boolean NULL DEFAULT false,
  "edited_at" timestamptz NULL,
  "is_deleted" boolean NULL DEFAULT false,
  "deleted_at" timestamptz NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "messages_conversation_id_fkey" FOREIGN KEY ("conversation_id") REFERENCES "conversations" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "messages_reply_to_id_fkey" FOREIGN KEY ("reply_to_id") REFERENCES "messages" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "messages_sender_id_fkey" FOREIGN KEY ("sender_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "notifications" table
CREATE TABLE "notifications" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "user_id" uuid NOT NULL,
  "type" character varying(50) NOT NULL,
  "title" character varying(255) NOT NULL,
  "message" text NOT NULL,
  "data" jsonb NULL,
  "is_read" boolean NULL DEFAULT false,
  "is_action_required" boolean NULL DEFAULT false,
  "action_url" character varying(500) NULL,
  "expires_at" timestamptz NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "read_at" timestamptz NULL,
  PRIMARY KEY ("id"),
  CONSTRAINT "notifications_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "payment_accounts" table
CREATE TABLE "payment_accounts" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_name" character varying(100) NOT NULL,
  "description" text NULL,
  "account_number" character varying(50) NULL,
  "bank_name" character varying(100) NULL,
  "bank_code" character varying(20) NULL,
  "account_holder_name" character varying(255) NULL,
  "paystack_subaccount_code" character varying(100) NULL,
  "paystack_subaccount_id" character varying(100) NULL,
  "is_active" boolean NULL DEFAULT true,
  "metadata" jsonb NULL,
  "created_by" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "payment_accounts_account_name_key" UNIQUE ("account_name"),
  CONSTRAINT "payment_accounts_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION
);
-- Create "payment_account_allocations" table
CREATE TABLE "payment_account_allocations" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "payment_id" uuid NOT NULL,
  "payment_account_id" uuid NOT NULL,
  "allocation_amount" numeric(10,2) NOT NULL,
  "allocation_percentage" numeric(5,2) NOT NULL,
  "is_primary" boolean NULL DEFAULT false,
  "notes" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "unique_payment_account" UNIQUE ("payment_id", "payment_account_id"),
  CONSTRAINT "payment_account_allocations_payment_account_id_fkey" FOREIGN KEY ("payment_account_id") REFERENCES "payment_accounts" ("id") ON UPDATE NO ACTION ON DELETE RESTRICT,
  CONSTRAINT "payment_account_allocations_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "payment_account_allocations_allocation_amount_check" CHECK (allocation_amount >= (0)::numeric),
  CONSTRAINT "payment_account_allocations_allocation_percentage_check" CHECK ((allocation_percentage >= (0)::numeric) AND (allocation_percentage <= (100)::numeric))
);
-- Create "payment_account_split_rules" table
CREATE TABLE "payment_account_split_rules" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "payment_type_id" uuid NOT NULL,
  "payment_account_id" uuid NOT NULL,
  "split_percentage" numeric(5,2) NOT NULL,
  "is_primary" boolean NULL DEFAULT false,
  "priority" integer NULL DEFAULT 0,
  "is_active" boolean NULL DEFAULT true,
  "paystack_split_code" character varying(100) NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "payment_account_split_rules_payment_type_id_payment_account_key" UNIQUE ("payment_type_id", "payment_account_id"),
  CONSTRAINT "payment_account_split_rules_payment_account_id_fkey" FOREIGN KEY ("payment_account_id") REFERENCES "payment_accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "payment_account_split_rules_payment_type_id_fkey" FOREIGN KEY ("payment_type_id") REFERENCES "payment_types" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "payment_account_split_rules_split_percentage_check" CHECK ((split_percentage >= (0)::numeric) AND (split_percentage <= (100)::numeric))
);
-- Create "payment_webhooks" table
CREATE TABLE "payment_webhooks" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "payment_id" uuid NULL,
  "gateway_id" uuid NOT NULL,
  "reference" character varying(100) NOT NULL,
  "event_type" character varying(100) NOT NULL,
  "processed" boolean NULL DEFAULT false,
  "processed_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "payment_webhooks_gateway_id_fkey" FOREIGN KEY ("gateway_id") REFERENCES "payment_gateways" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "payment_webhooks_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "practice_sessions" table
CREATE TABLE "practice_sessions" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "session_date" date NOT NULL,
  "practice_type" character varying(50) NULL,
  "duration_minutes" integer NULL,
  "notes" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "practice_sessions_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "reviews" table
CREATE TABLE "reviews" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "rating" integer NOT NULL,
  "review_text" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "reviews_account_id_key" UNIQUE ("account_id"),
  CONSTRAINT "reviews_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "reviews_rating_check" CHECK ((rating >= 1) AND (rating <= 5))
);
-- Create "game_formats" table
CREATE TABLE "game_formats" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(100) NOT NULL,
  "description" text NULL,
  "format_type" character varying(16) NOT NULL,
  "max_players" integer NULL,
  "scoring_type" character varying(30) NULL,
  "handicapping" boolean NULL DEFAULT false,
  "rules" jsonb NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "game_formats_name_unique" UNIQUE ("name"),
  CONSTRAINT "game_formats_format_type_check" CHECK ((format_type)::text = ANY ((ARRAY['individual'::character varying, 'pair'::character varying, 'team'::character varying])::text[]))
);
-- Create "scorecards" table
CREATE TABLE "scorecards" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NOT NULL,
  "description" text NULL,
  "hole_type" character varying(20) NULL DEFAULT 'full_18',
  "hole_count" integer NOT NULL,
  "is_default" boolean NULL DEFAULT false,
  "is_active" boolean NULL DEFAULT true,
  "created_by" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "scorecards_name_key" UNIQUE ("name"),
  CONSTRAINT "scorecards_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "chk_scorecard_hole_type" CHECK ((hole_type)::text = ANY ((ARRAY['front_9'::character varying, 'back_9'::character varying, 'full_18'::character varying])::text[])),
  CONSTRAINT "scorecards_hole_count_check" CHECK (hole_count = ANY (ARRAY[9, 18]))
);
-- Create "rounds" table
CREATE TABLE "rounds" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NULL,
  "type" character varying(20) NULL DEFAULT 'regular',
  "game_format_id" uuid NOT NULL,
  "scorecard_id" uuid NOT NULL,
  "code" character varying(10) NULL,
  "hole_type" character varying(20) NULL DEFAULT 'full_18',
  "hole_count" integer NOT NULL,
  "starting_hole" integer NULL DEFAULT 1,
  "start_date" date NOT NULL DEFAULT CURRENT_DATE,
  "start_time" time NULL,
  "end_date" date NULL,
  "notes" text NULL,
  "is_complete" boolean NULL DEFAULT false,
  "settings" jsonb NULL DEFAULT '{}',
  "created_by" uuid NOT NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "rounds_code_key" UNIQUE ("code"),
  CONSTRAINT "rounds_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "rounds_game_format_id_fkey" FOREIGN KEY ("game_format_id") REFERENCES "game_formats" ("id") ON UPDATE NO ACTION ON DELETE RESTRICT,
  CONSTRAINT "rounds_scorecard_id_fkey" FOREIGN KEY ("scorecard_id") REFERENCES "scorecards" ("id") ON UPDATE NO ACTION ON DELETE RESTRICT,
  CONSTRAINT "chk_hole_type" CHECK ((hole_type)::text = ANY ((ARRAY['front_9'::character varying, 'back_9'::character varying, 'full_18'::character varying])::text[])),
  CONSTRAINT "chk_starting_hole" CHECK ((starting_hole >= 1) AND (starting_hole <= 18)),
  CONSTRAINT "chk_type" CHECK ((type)::text = ANY ((ARRAY['regular'::character varying, 'tournament'::character varying, 'practice'::character varying, 'casual'::character varying])::text[])),
  CONSTRAINT "rounds_hole_count_check" CHECK (hole_count = ANY (ARRAY[9, 18]))
);
-- Create "tee_boxes" table
CREATE TABLE "tee_boxes" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NOT NULL,
  "color" character varying(20) NULL,
  "meters_total" integer NULL DEFAULT 0,
  "is_default" boolean NULL DEFAULT false,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tee_boxes_name_key" UNIQUE ("name")
);
-- Create "round_participants" table
CREATE TABLE "round_participants" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "round_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "tee_box_id" uuid NULL,
  "starting_hole" integer NULL DEFAULT 1,
  "status" character varying(20) NULL DEFAULT 'active',
  "is_guest" boolean NULL DEFAULT false,
  "green_fee_amount" numeric(8,2) NULL,
  "payment_id" uuid NULL,
  "qr_code" text NULL,
  "joined_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "round_participants_round_id_account_id_key" UNIQUE ("round_id", "account_id"),
  CONSTRAINT "round_participants_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "round_participants_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "round_participants_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "round_participants_tee_box_id_fkey" FOREIGN KEY ("tee_box_id") REFERENCES "tee_boxes" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "chk_participant_status" CHECK ((status)::text = ANY ((ARRAY['active'::character varying, 'invited'::character varying, 'declined'::character varying, 'completed'::character varying])::text[]))
);
-- Create "round_scores" table
CREATE TABLE "round_scores" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "round_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "entered_by" uuid NOT NULL,
  "tee_box_id" uuid NULL,
  "hole_number" integer NOT NULL,
  "strokes" integer NOT NULL,
  "notes" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "round_scores_round_id_account_id_hole_number_key" UNIQUE ("round_id", "account_id", "hole_number"),
  CONSTRAINT "round_scores_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "round_scores_entered_by_fkey" FOREIGN KEY ("entered_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE RESTRICT,
  CONSTRAINT "round_scores_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "round_scores_tee_box_id_fkey" FOREIGN KEY ("tee_box_id") REFERENCES "tee_boxes" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "round_scores_strokes_check" CHECK (strokes > 0)
);
-- Create "holes" table
CREATE TABLE "holes" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NULL,
  "hole_number" integer NOT NULL,
  "par" integer NOT NULL,
  "stroke_index" integer NULL,
  "description" text NULL,
  "is_active" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "holes_hole_number_key" UNIQUE ("hole_number")
);
-- Create "scorecard_holes" table
CREATE TABLE "scorecard_holes" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "scorecard_id" uuid NOT NULL,
  "hole_id" uuid NOT NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "scorecard_holes_scorecard_id_hole_id_key" UNIQUE ("scorecard_id", "hole_id"),
  CONSTRAINT "scorecard_holes_hole_id_fkey" FOREIGN KEY ("hole_id") REFERENCES "holes" ("id") ON UPDATE NO ACTION ON DELETE RESTRICT,
  CONSTRAINT "scorecard_holes_scorecard_id_fkey" FOREIGN KEY ("scorecard_id") REFERENCES "scorecards" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "scorecard_hole_tee_boxes" table
CREATE TABLE "scorecard_hole_tee_boxes" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "scorecard_hole_id" uuid NOT NULL,
  "tee_box_id" uuid NOT NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "scorecard_hole_tee_boxes_scorecard_hole_id_tee_box_id_key" UNIQUE ("scorecard_hole_id", "tee_box_id"),
  CONSTRAINT "scorecard_hole_tee_boxes_scorecard_hole_id_fkey" FOREIGN KEY ("scorecard_hole_id") REFERENCES "scorecard_holes" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "scorecard_hole_tee_boxes_tee_box_id_fkey" FOREIGN KEY ("tee_box_id") REFERENCES "tee_boxes" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "sessions" table
CREATE TABLE "sessions" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "refresh_token_hash" character varying(128) NOT NULL,
  "user_agent" text NULL,
  "ip_address" character varying(64) NULL,
  "status" character varying(20) NULL DEFAULT 'active',
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "last_seen_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "expires_at" timestamptz NOT NULL,
  "revoked_at" timestamptz NULL,
  PRIMARY KEY ("id"),
  CONSTRAINT "sessions_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "tee_box_holes" table
CREATE TABLE "tee_box_holes" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tee_box_id" uuid NOT NULL,
  "hole_id" uuid NOT NULL,
  "meters" integer NOT NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tee_box_holes_tee_box_id_hole_id_key" UNIQUE ("tee_box_id", "hole_id"),
  CONSTRAINT "tee_box_holes_hole_id_fkey" FOREIGN KEY ("hole_id") REFERENCES "holes" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tee_box_holes_tee_box_id_fkey" FOREIGN KEY ("tee_box_id") REFERENCES "tee_boxes" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "tee_times" table
CREATE TABLE "tee_times" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tee_date" date NOT NULL,
  "tee_time" time NOT NULL,
  "duration_minutes" integer NULL DEFAULT 15,
  "time_slot" character varying(20) NOT NULL,
  "max_players" integer NULL DEFAULT 4,
  "current_players" integer NULL DEFAULT 0,
  "member_base_price" numeric(8,2) NOT NULL,
  "non_member_base_price" numeric(8,2) NOT NULL,
  "discount_percentage" numeric(5,2) NULL DEFAULT 0.00,
  "final_price" numeric(8,2) NULL,
  "is_available" boolean NULL DEFAULT true,
  "is_cancelled" boolean NULL DEFAULT false,
  "cancellation_reason" text NULL,
  "notes" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tee_times_date_time_unique" UNIQUE ("tee_date", "tee_time"),
  CONSTRAINT "tee_times_current_players_non_negative" CHECK (current_players >= 0),
  CONSTRAINT "tee_times_current_players_not_exceed_max" CHECK (current_players <= max_players)
);
-- Create "tee_time_bookings" table
CREATE TABLE "tee_time_bookings" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tee_time_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "booking_reference" character varying(20) NOT NULL,
  "booking_date" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "players_count" integer NOT NULL,
  "total_price" numeric(8,2) NOT NULL,
  "price_per_player" numeric(8,2) NULL,
  "booking_status" character varying(20) NULL DEFAULT 'pending',
  "payment_id" uuid NULL,
  "payment_expires_at" timestamptz NULL,
  "special_requests" text NULL,
  "cancellation_reason" text NULL,
  "cancelled_at" timestamptz NULL,
  "refund_amount" numeric(8,2) NULL,
  "qr_code" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tee_time_bookings_booking_reference_key" UNIQUE ("booking_reference"),
  CONSTRAINT "tee_time_bookings_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tee_time_bookings_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "tee_time_bookings_tee_time_id_fkey" FOREIGN KEY ("tee_time_id") REFERENCES "tee_times" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tee_time_bookings_players_count_check" CHECK ((players_count >= 1) AND (players_count <= 4))
);
-- Create "tournaments" table
CREATE TABLE "tournaments" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(255) NOT NULL,
  "description" text NULL,
  "tournament_code" character varying(50) NOT NULL,
  "tournament_type" character varying(50) NULL DEFAULT 'stroke_play',
  "format" character varying(50) NULL DEFAULT 'team',
  "status" character varying(50) NULL DEFAULT 'draft',
  "registration_start_date" timestamptz NULL,
  "registration_end_date" timestamptz NULL,
  "start_date" date NOT NULL,
  "end_date" date NOT NULL,
  "max_participants" integer NULL,
  "min_participants" integer NULL DEFAULT 2,
  "entry_fee" numeric(10,2) NULL DEFAULT 0.00,
  "handicap_required" boolean NULL DEFAULT false,
  "min_handicap" numeric(4,1) NULL,
  "max_handicap" numeric(4,1) NULL,
  "prizes" jsonb NULL,
  "rules" text NULL,
  "terms_and_conditions" text NULL,
  "number_of_rounds" integer NULL DEFAULT 1,
  "created_by" uuid NOT NULL,
  "is_active" boolean NULL DEFAULT true,
  "is_public" boolean NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournaments_tournament_code_key" UNIQUE ("tournament_code"),
  CONSTRAINT "tournaments_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "tournaments_dates_check" CHECK (end_date >= start_date),
  CONSTRAINT "tournaments_participants_check" CHECK ((max_participants IS NULL) OR (max_participants >= min_participants)),
  CONSTRAINT "tournaments_registration_dates_check" CHECK ((registration_end_date IS NULL) OR (registration_start_date IS NULL) OR (registration_end_date >= registration_start_date))
);
-- Create "tournament_registrations" table
CREATE TABLE "tournament_registrations" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tournament_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "registration_number" character varying(50) NOT NULL,
  "status" character varying(50) NULL DEFAULT 'pending',
  "handicap_at_registration" numeric(4,1) NULL,
  "payment_id" uuid NULL,
  "payment_status" character varying(20) NULL DEFAULT 'pending',
  "registration_metadata" jsonb NULL,
  "registered_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "confirmed_at" timestamptz NULL,
  "cancelled_at" timestamptz NULL,
  "cancellation_reason" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_registrations_registration_number_key" UNIQUE ("registration_number"),
  CONSTRAINT "tournament_registrations_tournament_id_account_id_key" UNIQUE ("tournament_id", "account_id"),
  CONSTRAINT "tournament_registrations_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_registrations_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "tournament_registrations_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "tournament_teams" table
CREATE TABLE "tournament_teams" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tournament_id" uuid NOT NULL,
  "team_name" character varying(255) NULL,
  "status" character varying(50) NULL DEFAULT 'active',
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_teams_tournament_id_team_name_key" UNIQUE ("tournament_id", "team_name"),
  CONSTRAINT "tournament_teams_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "tournament_results" table
CREATE TABLE "tournament_results" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tournament_id" uuid NOT NULL,
  "team_id" uuid NULL,
  "total_score" integer NOT NULL,
  "total_score_relative_to_par" integer NULL,
  "rounds_played" integer NULL DEFAULT 0,
  "position" integer NULL,
  "status" character varying(50) NULL DEFAULT 'completed',
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_results_team_id_fkey" FOREIGN KEY ("team_id") REFERENCES "tournament_teams" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION,
  CONSTRAINT "tournament_results_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "tournament_rounds" table
CREATE TABLE "tournament_rounds" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "tournament_id" uuid NOT NULL,
  "round_id" uuid NOT NULL,
  "round_number" integer NOT NULL,
  "round_date" date NOT NULL,
  "tee_time_start" time NULL,
  "is_final_round" boolean NULL DEFAULT false,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_rounds_round_id_key" UNIQUE ("round_id"),
  CONSTRAINT "tournament_rounds_tournament_id_round_number_key" UNIQUE ("tournament_id", "round_number"),
  CONSTRAINT "tournament_rounds_round_id_fkey" FOREIGN KEY ("round_id") REFERENCES "rounds" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_rounds_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_rounds_round_number_check" CHECK (round_number > 0)
);
-- Create "tournament_team_members" table
CREATE TABLE "tournament_team_members" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "team_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "role" character varying(50) NULL DEFAULT 'member',
  "joined_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_team_members_team_id_account_id_key" UNIQUE ("team_id", "account_id"),
  CONSTRAINT "tournament_team_members_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "tournament_team_members_team_id_fkey" FOREIGN KEY ("team_id") REFERENCES "tournament_teams" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "verification_tokens" table
CREATE TABLE "verification_tokens" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "otp" character varying(6) NULL,
  "token_type" character varying(50) NOT NULL,
  "is_used" boolean NULL DEFAULT false,
  "expires_at" timestamptz NOT NULL,
  "used_at" timestamptz NULL,
  "metadata" jsonb NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "verification_tokens_account_id_token_type_otp_created_at_key" UNIQUE ("account_id", "token_type", "otp", "created_at"),
  CONSTRAINT "verification_tokens_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
