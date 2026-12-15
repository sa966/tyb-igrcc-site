-- Modify "account_deletion_requests" table: what deactivation changed (booking reminders cleared, memberships whose auto-renewal was turned off, Paystack subscriptions cancelled), so staff undoing a deletion get an accurate follow-up list
ALTER TABLE "account_deletion_requests" ADD COLUMN "deactivation_changes" jsonb NULL;
