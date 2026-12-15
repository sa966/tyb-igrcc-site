-- Create "handicap_change_requests" table
CREATE TABLE "handicap_change_requests" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "current_handicap" numeric(4,1) NULL,
  "requested_handicap" numeric(4,1) NOT NULL,
  "reason" text NULL,
  "status" character varying(20) NOT NULL DEFAULT 'pending',
  "reviewed_by" uuid NULL,
  "reviewed_at" timestamptz NULL,
  "review_note" text NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "handicap_change_requests_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "handicap_change_requests_reviewed_by_fkey" FOREIGN KEY ("reviewed_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "chk_handicap_change_requests_status" CHECK ((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying])::text[])),
  CONSTRAINT "chk_handicap_change_requests_range" CHECK ((requested_handicap >= (-10)::numeric) AND (requested_handicap <= (54)::numeric))
);
-- Create index "idx_handicap_change_requests_account_id" to table: "handicap_change_requests"
CREATE INDEX "idx_handicap_change_requests_account_id" ON "handicap_change_requests" ("account_id");
-- Create index "idx_handicap_change_requests_status" to table: "handicap_change_requests"
CREATE INDEX "idx_handicap_change_requests_status" ON "handicap_change_requests" ("status");
-- At most one pending request per account
CREATE UNIQUE INDEX "uq_handicap_change_requests_one_pending" ON "handicap_change_requests" ("account_id") WHERE ((status)::text = 'pending'::text);
