-- Create "support_requests" table: in-app support requests from golfers (complaints, refunds, booking/payment problems), worked by staff in the admin Support inbox
CREATE TABLE "support_requests" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "reference" character varying(20) NOT NULL,
  "account_id" uuid NOT NULL,
  "category" character varying(20) NOT NULL,
  "subject" character varying(120) NOT NULL,
  "message" text NOT NULL,
  "booking_id" uuid NULL,
  "payment_id" uuid NULL,
  "status" character varying(20) NOT NULL DEFAULT 'open',
  "assigned_to" uuid NULL,
  "last_message_at" timestamptz NOT NULL DEFAULT now(),
  "resolved_at" timestamptz NULL,
  "created_at" timestamptz NOT NULL DEFAULT now(),
  "updated_at" timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY ("id"),
  CONSTRAINT "support_requests_reference_key" UNIQUE ("reference"),
  CONSTRAINT "support_requests_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "support_requests_booking_id_fkey" FOREIGN KEY ("booking_id") REFERENCES "tee_time_bookings" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "support_requests_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "support_requests_assigned_to_fkey" FOREIGN KEY ("assigned_to") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "support_requests_category_check" CHECK ((category)::text = ANY ((ARRAY['refund'::character varying, 'booking'::character varying, 'payment'::character varying, 'membership'::character varying, 'app'::character varying, 'other'::character varying])::text[])),
  CONSTRAINT "support_requests_status_check" CHECK ((status)::text = ANY ((ARRAY['open'::character varying, 'in_progress'::character varying, 'resolved'::character varying, 'closed'::character varying])::text[])),
  CONSTRAINT "support_requests_message_check" CHECK (char_length(message) <= 4000)
);
-- Create index "idx_support_requests_account" to table: "support_requests": a golfer's own requests
CREATE INDEX "idx_support_requests_account" ON "support_requests" ("account_id", "created_at" DESC);
-- Create index "idx_support_requests_status" to table: "support_requests": the staff inbox
CREATE INDEX "idx_support_requests_status" ON "support_requests" ("status", "last_message_at" DESC);
-- Create "support_messages" table: the thread on a support request (the golfer's first message is the first row)
CREATE TABLE "support_messages" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "request_id" uuid NOT NULL,
  "author_account_id" uuid NULL,
  "author_role" character varying(10) NOT NULL,
  "body" text NOT NULL,
  "created_at" timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY ("id"),
  CONSTRAINT "support_messages_request_id_fkey" FOREIGN KEY ("request_id") REFERENCES "support_requests" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "support_messages_author_account_id_fkey" FOREIGN KEY ("author_account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "support_messages_author_role_check" CHECK ((author_role)::text = ANY ((ARRAY['golfer'::character varying, 'staff'::character varying])::text[])),
  CONSTRAINT "support_messages_body_check" CHECK (char_length(body) <= 4000)
);
-- Create index "idx_support_messages_request" to table: "support_messages"
CREATE INDEX "idx_support_messages_request" ON "support_messages" ("request_id", "created_at");
