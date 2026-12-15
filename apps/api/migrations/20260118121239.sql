-- Drop triggers and functions no longer needed
DROP TRIGGER IF EXISTS create_membership_history_trigger ON account_memberships;
DROP TRIGGER IF EXISTS audit_membership_history_trigger ON account_membership_history;
DROP FUNCTION IF EXISTS create_membership_history();
DROP FUNCTION IF EXISTS log_membership_history_update_audit();

-- Modify "account_memberships" table
ALTER TABLE "account_memberships" DROP CONSTRAINT "account_memberships_account_id_membership_plan_id_key", DROP CONSTRAINT "account_memberships_membership_number_key", ADD CONSTRAINT "account_memberships_account_id_membership_plan_id_start_dat_key" UNIQUE ("account_id", "membership_plan_id", "start_date", "end_date");

-- Data migration: Move records from history to memberships
INSERT INTO account_memberships (
    account_id,
    membership_plan_id,
    membership_number,
    status,
    start_date,
    end_date,
    renewal_date,
    auto_renewal,
    form_url,
    payment_id,
    created_at,
    updated_at
)
SELECT 
    account_id,
    membership_plan_id,
    COALESCE(membership_number, 'TYB' || UPPER(SUBSTRING(MD5(RANDOM()::TEXT || CLOCK_TIMESTAMP()::TEXT), 1, 9))),
    status,
    start_date,
    end_date,
    renewal_date,
    auto_renewal,
    form_url,
    payment_id,
    created_at,
    updated_at
FROM account_membership_history
ON CONFLICT (account_id, membership_plan_id, start_date, end_date) DO NOTHING;

-- Drop "account_membership_history" table
DROP TABLE "account_membership_history";
