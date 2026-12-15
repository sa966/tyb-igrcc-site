-- Modify "tee_time_bookings" table: per-seat price breakdown and cancel/refund audit fields
ALTER TABLE "tee_time_bookings" ADD COLUMN "price_breakdown" jsonb NULL, ADD COLUMN "cancelled_by" uuid NULL, ADD COLUMN "refunded_at" timestamptz NULL, ADD CONSTRAINT "tee_time_bookings_cancelled_by_fkey" FOREIGN KEY ("cancelled_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL;
-- Create index "wallet_transactions_refund_payment_id_key" to table: "wallet_transactions"
-- A payment can be refunded to a wallet at most once (cancel, closure and
-- late-payment refunds racing). Pre-deploy check -- must return no rows:
--   SELECT payment_id, COUNT(*) FROM wallet_transactions
--   WHERE type = 'refund' AND payment_id IS NOT NULL GROUP BY payment_id HAVING COUNT(*) > 1;
CREATE UNIQUE INDEX "wallet_transactions_refund_payment_id_key" ON "wallet_transactions" ("payment_id") WHERE ((type)::text = 'refund'::text);
