-- Modify "accounts" table: in-app account deletion (deactivated now, anonymised after 30 days) and sign-up consent
ALTER TABLE "accounts"
  ADD COLUMN "deletion_requested_at" timestamptz NULL,
  ADD COLUMN "anonymized_at" timestamptz NULL,
  ADD COLUMN "accepted_terms_at" timestamptz NULL;
-- Create index "idx_accounts_deletion_due" to table: "accounts": the anonymisation worker's scan
CREATE INDEX "idx_accounts_deletion_due" ON "accounts" ("deletion_requested_at") WHERE ((deletion_requested_at IS NOT NULL) AND (anonymized_at IS NULL));
-- Create "account_deletion_requests" table: in-app deletions and public web-form tickets (staff verify before anything is deleted)
CREATE TABLE "account_deletion_requests" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NULL,
  "source" character varying(20) NOT NULL,
  "status" character varying(20) NOT NULL DEFAULT 'pending',
  "requester_name" character varying(200) NULL,
  "requester_email" character varying(255) NULL,
  "requester_phone" character varying(50) NULL,
  "requester_tybid" character varying(40) NULL,
  "reason" text NULL,
  "ip_address" character varying(64) NULL,
  "was_active" boolean NULL,
  "staff_note" text NULL,
  "requested_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "processed_by" uuid NULL,
  "processed_at" timestamptz NULL,
  "cancelled_by" uuid NULL,
  "cancelled_at" timestamptz NULL,
  "completed_at" timestamptz NULL,
  PRIMARY KEY ("id"),
  CONSTRAINT "account_deletion_requests_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "account_deletion_requests_processed_by_fkey" FOREIGN KEY ("processed_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "account_deletion_requests_cancelled_by_fkey" FOREIGN KEY ("cancelled_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "account_deletion_requests_source_check" CHECK ((source)::text = ANY ((ARRAY['app'::character varying, 'web_form'::character varying])::text[])),
  CONSTRAINT "account_deletion_requests_status_check" CHECK ((status)::text = ANY ((ARRAY['pending'::character varying, 'scheduled'::character varying, 'cancelled'::character varying, 'rejected'::character varying, 'completed'::character varying])::text[]))
);
-- Create index "idx_account_deletion_requests_status" to table: "account_deletion_requests"
CREATE INDEX "idx_account_deletion_requests_status" ON "account_deletion_requests" ("status", "requested_at" DESC);
-- Create index "idx_account_deletion_requests_account" to table: "account_deletion_requests"
CREATE INDEX "idx_account_deletion_requests_account" ON "account_deletion_requests" ("account_id");
-- Create index "idx_account_deletion_requests_ip" to table: "account_deletion_requests": public form rate limit
CREATE INDEX "idx_account_deletion_requests_ip" ON "account_deletion_requests" ("ip_address", "requested_at" DESC);
-- Create "legal_documents" table: staff-editable privacy policy, terms and club rules (plain text with headings)
CREATE TABLE "legal_documents" (
  "slug" character varying(30) NOT NULL,
  "title" character varying(200) NOT NULL,
  "body" text NOT NULL,
  "updated_by" uuid NULL,
  "created_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("slug"),
  CONSTRAINT "legal_documents_updated_by_fkey" FOREIGN KEY ("updated_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "legal_documents_slug_check" CHECK ((slug)::text = ANY ((ARRAY['privacy'::character varying, 'terms'::character varying, 'club_rules'::character varying])::text[]))
);
