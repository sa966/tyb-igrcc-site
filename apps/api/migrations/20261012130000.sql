-- Modify "tee_time_bookings" table: record WHO/WHAT cancelled a booking and the status it was cancelled from, so a late payment only reinstates/refunds a booking the payment-expiry cleanup cancelled before it was ever confirmed
ALTER TABLE "tee_time_bookings"
  ADD COLUMN "cancellation_source" character varying(30) NULL,
  ADD COLUMN "cancelled_from_status" character varying(20) NULL;
-- Backfill: bookings the expiry cleanup already cancelled (system cancel, no actor, the cleanup's reason)
UPDATE "tee_time_bookings"
  SET "cancellation_source" = 'payment_expiry', "cancelled_from_status" = 'pending'
  WHERE "booking_status" = 'cancelled'
    AND "cancelled_by" IS NULL
    AND "cancellation_reason" = 'Payment not completed within time limit'
    AND "cancellation_source" IS NULL;
