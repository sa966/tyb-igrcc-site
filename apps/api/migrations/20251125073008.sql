-- Modify "verification_tokens" table
ALTER TABLE "verification_tokens" ALTER COLUMN "account_id" DROP NOT NULL;
