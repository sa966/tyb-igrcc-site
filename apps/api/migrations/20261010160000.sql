-- Create index "wallet_transactions_topup_payment_id_key" to table: "wallet_transactions"
-- A Paystack top-up payment can credit a wallet at most once (webhook and
-- client verify racing on different workers). Pre-deploy check -- must return
-- no rows, otherwise reconcile the double credits first:
--   SELECT payment_id, COUNT(*) FROM wallet_transactions
--   WHERE type = 'topup' AND payment_id IS NOT NULL GROUP BY payment_id HAVING COUNT(*) > 1;
CREATE UNIQUE INDEX "wallet_transactions_topup_payment_id_key" ON "wallet_transactions" ("payment_id") WHERE ((type)::text = 'topup'::text);
