-- Create "wallets" table
CREATE TABLE "wallets" (
  "account_id" uuid NOT NULL,
  "balance" numeric(10,2) NOT NULL DEFAULT 0,
  "currency" character varying(3) NOT NULL DEFAULT 'NGN',
  "created_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("account_id"),
  CONSTRAINT "wallets_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON DELETE CASCADE,
  CONSTRAINT "wallets_balance_check" CHECK (balance >= 0)
);
-- Create "wallet_transactions" table
CREATE TABLE "wallet_transactions" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "type" character varying(20) NOT NULL,
  "amount" numeric(10,2) NOT NULL,
  "balance_after" numeric(10,2) NOT NULL,
  "payment_id" uuid NULL,
  "notes" text NULL,
  "created_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "wallet_transactions_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON DELETE CASCADE,
  CONSTRAINT "wallet_transactions_payment_id_fkey" FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") ON DELETE SET NULL,
  CONSTRAINT "wallet_transactions_type_check" CHECK (type IN ('topup', 'debit', 'refund')),
  CONSTRAINT "wallet_transactions_amount_check" CHECK (amount > 0)
);
-- Create index "idx_wallet_transactions_account_created" to table: "wallet_transactions"
CREATE INDEX "idx_wallet_transactions_account_created" ON "wallet_transactions" ("account_id", "created_at" DESC);
-- Seed "wallet_topup" payment type
INSERT INTO "payment_types" ("id", "name", "code", "description", "is_active")
VALUES ('550e8400-e29b-41d4-a716-446655440257', 'Wallet Top-up', 'wallet_topup', 'Funding a golfer''s TYB wallet balance', true)
ON CONFLICT DO NOTHING;
