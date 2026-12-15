-- Only accounts with a linked membership have a membership number. Clear the
-- numbers that were given to every account with a TYBID. The old trigger
-- would put them straight back (03/04 schema files are applied after
-- migrations), so it is paused for this one update.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_accounts_membership_number_from_tybid') THEN
    ALTER TABLE "accounts" DISABLE TRIGGER "trg_accounts_membership_number_from_tybid";
  END IF;
  UPDATE "accounts" a
  SET "membership_number" = NULL
  WHERE a."membership_number" IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM "account_memberships" m WHERE m."account_id" = a."id");
  IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_accounts_membership_number_from_tybid') THEN
    ALTER TABLE "accounts" ENABLE TRIGGER "trg_accounts_membership_number_from_tybid";
  END IF;
END $$;
