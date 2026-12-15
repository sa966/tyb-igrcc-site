-- Staff email broadcasts: one row per send, with progress counters.
CREATE TABLE "email_campaigns" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "name" character varying(120) NOT NULL,
  "subject" character varying(150) NOT NULL,
  "message" jsonb NOT NULL,
  "audience" jsonb NOT NULL,
  "recipient_count" integer NOT NULL DEFAULT 0,
  "sent_count" integer NOT NULL DEFAULT 0,
  "failed_count" integer NOT NULL DEFAULT 0,
  "status" character varying(20) NOT NULL DEFAULT 'sending',
  "created_by" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "finished_at" timestamptz NULL,
  PRIMARY KEY ("id"),
  CONSTRAINT "email_campaigns_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION
);
CREATE INDEX "idx_email_campaigns_created_at" ON "email_campaigns" ("created_at" DESC);
