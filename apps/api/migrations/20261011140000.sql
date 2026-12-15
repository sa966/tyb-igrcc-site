-- Rich club news: post types, sanitized rich body, gallery, CTA, scheduling with admin approval, expiry, urgent posts
ALTER TABLE "club_news" DROP CONSTRAINT "club_news_status_check";
ALTER TABLE "club_news"
  ADD COLUMN "post_type" character varying(20) NOT NULL DEFAULT 'announcement',
  ADD COLUMN "body_doc" jsonb NULL,
  ADD COLUMN "image_thumb_url" character varying(1000) NULL,
  ADD COLUMN "gallery" jsonb NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN "cta" jsonb NULL,
  ADD COLUMN "tournament_id" uuid NULL,
  ADD COLUMN "valid_until" timestamptz NULL,
  ADD COLUMN "is_urgent" boolean NOT NULL DEFAULT false,
  ADD COLUMN "publish_at" timestamptz NULL,
  ADD COLUMN "expires_at" timestamptz NULL,
  ADD COLUMN "approved_by" uuid NULL,
  ADD COLUMN "approved_at" timestamptz NULL,
  ADD COLUMN "updated_by" uuid NULL,
  ADD COLUMN "event_start" timestamptz NULL,
  ADD COLUMN "event_end" timestamptz NULL,
  ADD COLUMN "location" character varying(255) NULL,
  ADD COLUMN "capacity" integer NULL,
  ADD COLUMN "show_attendees" boolean NOT NULL DEFAULT true,
  ADD COLUMN "event_cancelled_at" timestamptz NULL,
  ADD COLUMN "event_cancel_reason" character varying(500) NULL,
  ADD CONSTRAINT "club_news_status_check" CHECK ((status)::text = ANY ((ARRAY['draft'::character varying, 'pending_approval'::character varying, 'scheduled'::character varying, 'published'::character varying])::text[])),
  ADD CONSTRAINT "club_news_post_type_check" CHECK ((post_type)::text = ANY ((ARRAY['announcement'::character varying, 'event'::character varying, 'tournament'::character varying, 'offer'::character varying, 'course_update'::character varying])::text[])),
  ADD CONSTRAINT "club_news_capacity_check" CHECK ((capacity IS NULL) OR (capacity > 0)),
  ADD CONSTRAINT "club_news_tournament_id_fkey" FOREIGN KEY ("tournament_id") REFERENCES "tournaments" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  ADD CONSTRAINT "club_news_approved_by_fkey" FOREIGN KEY ("approved_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  ADD CONSTRAINT "club_news_updated_by_fkey" FOREIGN KEY ("updated_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL;
-- Create index "idx_club_news_scheduled" to table: "club_news": the scheduled-publish worker's claim scan
CREATE INDEX "idx_club_news_scheduled" ON "club_news" ("publish_at") WHERE ((status)::text = 'scheduled'::text);
-- Create index "idx_club_news_events" to table: "club_news": the event-reminder worker's scan
CREATE INDEX "idx_club_news_events" ON "club_news" ("event_start") WHERE ((post_type)::text = 'event'::text);
-- Create "club_news_rsvps" table: one row per golfer "going" to an event post (un-RSVP deletes the row)
CREATE TABLE "club_news_rsvps" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "news_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "created_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "club_news_rsvps_news_id_account_id_key" UNIQUE ("news_id", "account_id"),
  CONSTRAINT "club_news_rsvps_news_id_fkey" FOREIGN KEY ("news_id") REFERENCES "club_news" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "club_news_rsvps_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "club_news_event_reminders" table: claim per (event, golfer, reminder kind, event start) so each reminder is sent once; a rescheduled event gets fresh reminders
CREATE TABLE "club_news_event_reminders" (
  "news_id" uuid NOT NULL,
  "account_id" uuid NOT NULL,
  "kind" character varying(10) NOT NULL,
  "event_start" timestamptz NOT NULL,
  "sent_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("news_id", "account_id", "kind", "event_start"),
  CONSTRAINT "club_news_event_reminders_news_id_fkey" FOREIGN KEY ("news_id") REFERENCES "club_news" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "club_news_event_reminders_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create "club_news_push_caps" table: last club-news push per golfer, claimed atomically to cap pushes at one per 4 hours
CREATE TABLE "club_news_push_caps" (
  "account_id" uuid NOT NULL,
  "last_push_at" timestamptz NOT NULL,
  "last_news_id" uuid NULL,
  PRIMARY KEY ("account_id"),
  CONSTRAINT "club_news_push_caps_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
