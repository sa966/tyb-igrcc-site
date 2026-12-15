-- Modify "account_memberships" table
ALTER TABLE "account_memberships" ADD COLUMN "apple_original_transaction_id" character varying(255) NULL, ADD COLUMN "apple_product_id" character varying(255) NULL, ADD COLUMN "apple_environment" character varying(50) NULL, ADD COLUMN "apple_expires_at" timestamptz NULL, ADD COLUMN "apple_auto_renew_status" boolean NULL;
-- Create index "idx_account_memberships_apple_original_txn_unique" to table: "account_memberships"
CREATE UNIQUE INDEX "idx_account_memberships_apple_original_txn_unique" ON "account_memberships" ("apple_original_transaction_id") WHERE (apple_original_transaction_id IS NOT NULL);
-- Create "apple_notification_events" table
CREATE TABLE "apple_notification_events" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "notification_uuid" character varying(255) NOT NULL,
  "notification_type" character varying(100) NULL,
  "subtype" character varying(100) NULL,
  "original_transaction_id" character varying(255) NULL,
  "signed_payload" text NULL,
  "decoded_payload" jsonb NULL,
  "processed" boolean NULL DEFAULT false,
  "processed_at" timestamptz NULL,
  "processing_error" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "apple_notification_events_notification_uuid_key" UNIQUE ("notification_uuid")
);
