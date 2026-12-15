-- A TYBID is the person's Membership ID (shown as TYB/K030), so only members
-- have one. Accounts no longer get a TYBID when created; it is issued with
-- their first membership (ensure_account_membership_number and the payment
-- paths already do this). Golfer and guest accounts with no membership lose
-- the one they were given at sign-up; staff accounts keep theirs.
DROP TRIGGER IF EXISTS "generate_tybid_trigger" ON "accounts";
UPDATE "accounts" a
SET "tybid" = NULL, "updated_at" = CURRENT_TIMESTAMP
WHERE a."tybid" IS NOT NULL
  AND a."account_type" IN ('golfer', 'guest')
  AND NOT EXISTS (SELECT 1 FROM "account_memberships" m WHERE m."account_id" = a."id");
