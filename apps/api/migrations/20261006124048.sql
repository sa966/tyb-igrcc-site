-- Create "broadcasts" table
CREATE TABLE "broadcasts" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "title" character varying(255) NOT NULL,
  "message" text NOT NULL,
  "action_url" character varying(500) NULL,
  "account_types" jsonb NULL,
  "send_push" boolean NULL DEFAULT true,
  "send_email" boolean NULL DEFAULT false,
  "recipient_count" integer NOT NULL DEFAULT 0,
  "created_by" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "broadcasts_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION
);
