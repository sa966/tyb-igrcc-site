-- Modify "accounts" table
ALTER TABLE "accounts" ADD COLUMN "membership_sync_completed" boolean NULL DEFAULT false, ADD COLUMN "membership_synced_at" timestamptz NULL;
-- Create "membership_sync_requests" table
CREATE TABLE "membership_sync_requests" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "requester_account_id" uuid NOT NULL,
  "target_account_id" uuid NOT NULL,
  "tybid" character varying(100) NOT NULL,
  "requester_email" character varying(255) NULL,
  "status" character varying(20) NOT NULL DEFAULT 'pending',
  "review_note" text NULL,
  "reviewed_by" uuid NULL,
  "reviewed_at" timestamptz NULL,
  "merged_account_id" uuid NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "membership_sync_requests_merged_account_id_fkey" FOREIGN KEY ("merged_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "membership_sync_requests_requester_account_id_fkey" FOREIGN KEY ("requester_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "membership_sync_requests_reviewed_by_fkey" FOREIGN KEY ("reviewed_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "membership_sync_requests_target_account_id_fkey" FOREIGN KEY ("target_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create index "idx_membership_sync_requests_status_created_at" to table: "membership_sync_requests"
CREATE INDEX "idx_membership_sync_requests_status_created_at" ON "membership_sync_requests" ("status", "created_at" DESC);
-- Create index "uq_membership_sync_requests_pending_pair" to table: "membership_sync_requests"
CREATE UNIQUE INDEX "uq_membership_sync_requests_pending_pair" ON "membership_sync_requests" ("requester_account_id", "target_account_id") WHERE ((status)::text = 'pending'::text);
