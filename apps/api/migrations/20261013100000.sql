-- Legacy Apple memberships move onto the calendar year (client decision):
-- an App Store-linked row whose end_date is Apple's anniversary rather than
-- 31 December now ends on 31 December of the year it currently ends in.
-- apple_expires_at is kept as the App Store record. A row the expiry sweep
-- already closed is re-opened only when Apple shows it paid through today
-- (apple_expires_at in the future). Rows whose extended period would overlap
-- another active row of the same person (or clash with the one-row-per-period
-- index) are left for staff to review.
UPDATE "account_memberships" am
SET "end_date" = make_date(EXTRACT(YEAR FROM am."end_date")::int, 12, 31),
    "renewal_date" = CASE WHEN am."renewal_date" IS NULL THEN NULL
                          ELSE make_date(EXTRACT(YEAR FROM am."end_date")::int, 12, 31) END,
    "status" = 'active',
    "updated_at" = CURRENT_TIMESTAMP
WHERE am."apple_original_transaction_id" IS NOT NULL
  AND (EXTRACT(MONTH FROM am."end_date") <> 12 OR EXTRACT(DAY FROM am."end_date") <> 31)
  AND (
        LOWER(COALESCE(am."status", '')) = 'active'
     OR (LOWER(COALESCE(am."status", '')) = 'expired'
         AND am."apple_expires_at" IS NOT NULL
         AND am."apple_expires_at" >= CURRENT_TIMESTAMP
         AND make_date(EXTRACT(YEAR FROM am."end_date")::int, 12, 31) >= CURRENT_DATE)
  )
  AND NOT EXISTS (
        SELECT 1 FROM "account_memberships" other
        WHERE other."account_id" = am."account_id"
          AND other."id" <> am."id"
          AND LOWER(COALESCE(other."status", '')) = 'active'
          AND other."start_date" <= make_date(EXTRACT(YEAR FROM am."end_date")::int, 12, 31)
          AND other."end_date" >= am."start_date"
  )
  AND NOT EXISTS (
        SELECT 1 FROM "account_memberships" same_period
        WHERE same_period."account_id" = am."account_id"
          AND same_period."membership_plan_id" = am."membership_plan_id"
          AND same_period."id" <> am."id"
          AND same_period."start_date" = am."start_date"
          AND same_period."end_date" = make_date(EXTRACT(YEAR FROM am."end_date")::int, 12, 31)
          AND LOWER(COALESCE(same_period."status", '')) NOT IN ('pending', 'cancelled')
  );
-- (Paystack recurring billing is switched off by the membership billing
-- worker / POST /memberships/admin/cancel-recurring/, not here, so that the
-- affected members can be notified once.)
