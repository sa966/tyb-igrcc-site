-- Create "notification_templates" table
CREATE TABLE "notification_templates" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "key" character varying(80) NOT NULL,
  "category" character varying(30) NOT NULL,
  "name" character varying(120) NOT NULL,
  "variants" jsonb NOT NULL DEFAULT '[]',
  "channels" jsonb NOT NULL DEFAULT '{"push": true, "email": false, "in_app": true}',
  "is_active" boolean NOT NULL DEFAULT true,
  "updated_by" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "notification_templates_key_key" UNIQUE ("key"),
  CONSTRAINT "notification_templates_updated_by_fkey" FOREIGN KEY ("updated_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL
);
-- Create "notification_preferences" table
CREATE TABLE "notification_preferences" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "category" character varying(30) NOT NULL,
  "push" boolean NOT NULL DEFAULT true,
  "in_app" boolean NOT NULL DEFAULT true,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "notification_preferences_account_category_unique" UNIQUE ("account_id", "category"),
  CONSTRAINT "notification_preferences_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "booking_nudge_preferences" table
CREATE TABLE "booking_nudge_preferences" (
  "account_id" uuid NOT NULL,
  "enabled" boolean NOT NULL DEFAULT true,
  "nudge_time" time NULL,
  "last_nudged_on" date NULL,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("account_id"),
  CONSTRAINT "booking_nudge_preferences_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "booking_reminders" table
CREATE TABLE "booking_reminders" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "remind_at" timestamptz NOT NULL,
  "target_date" date NULL,
  "note" character varying(280) NULL,
  "status" character varying(20) NOT NULL DEFAULT 'scheduled',
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "sent_at" timestamptz NULL,
  PRIMARY KEY ("id"),
  CONSTRAINT "booking_reminders_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "booking_reminders_status_check" CHECK ((status)::text = ANY ((ARRAY['scheduled'::character varying, 'sent'::character varying, 'cancelled'::character varying])::text[]))
);
-- Create index "idx_booking_reminders_due" to table: "booking_reminders"
CREATE INDEX "idx_booking_reminders_due" ON "booking_reminders" ("status", "remind_at");
-- Create index "idx_booking_reminders_account" to table: "booking_reminders"
CREATE INDEX "idx_booking_reminders_account" ON "booking_reminders" ("account_id");
-- Create "club_news" table
CREATE TABLE "club_news" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "title" character varying(200) NOT NULL,
  "summary" character varying(500) NULL,
  "body" text NULL,
  "image_url" character varying(1000) NULL,
  "category" character varying(50) NOT NULL DEFAULT 'general',
  "is_pinned" boolean NOT NULL DEFAULT false,
  "status" character varying(20) NOT NULL DEFAULT 'draft',
  "published_at" timestamptz NULL,
  "created_by" uuid NULL,
  "push_sent_at" timestamptz NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "club_news_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "club_news_status_check" CHECK ((status)::text = ANY ((ARRAY['draft'::character varying, 'published'::character varying])::text[]))
);
-- Create index "idx_club_news_feed" to table: "club_news"
CREATE INDEX "idx_club_news_feed" ON "club_news" ("status", "is_pinned", "published_at" DESC);
