-- Trigger to auto-generate round codes
DROP TRIGGER IF EXISTS generate_round_code_trigger ON rounds;
CREATE TRIGGER generate_round_code_trigger
    BEFORE INSERT ON rounds
    FOR EACH ROW
    WHEN (NEW.code IS NULL)
    EXECUTE FUNCTION generate_round_code();

-- Trigger to auto-generate membership numbers
-- DROP TRIGGER IF EXISTS generate_membership_number_trigger ON account_memberships;
-- CREATE TRIGGER generate_membership_number_trigger
--     BEFORE INSERT ON account_memberships
--     FOR EACH ROW
--     EXECUTE FUNCTION generate_membership_number();

-- Trigger to auto-generate tournament codes
DROP TRIGGER IF EXISTS generate_tournament_code_trigger ON tournaments;
CREATE TRIGGER generate_tournament_code_trigger
    BEFORE INSERT ON tournaments
    FOR EACH ROW
    WHEN (NEW.tournament_code IS NULL)
    EXECUTE FUNCTION generate_tournament_code();

-- Trigger to auto-generate registration numbers
DROP TRIGGER IF EXISTS generate_registration_number_trigger ON tournament_registrations;
CREATE TRIGGER generate_registration_number_trigger
    BEFORE INSERT ON tournament_registrations
    FOR EACH ROW
    WHEN (NEW.registration_number IS NULL)
    EXECUTE FUNCTION generate_registration_number();

-- Trigger to auto-generate booking references
DROP TRIGGER IF EXISTS generate_booking_reference_trigger ON tee_time_bookings;
CREATE TRIGGER generate_booking_reference_trigger
    BEFORE INSERT ON tee_time_bookings
    FOR EACH ROW
    EXECUTE FUNCTION generate_booking_reference();

-- Trigger to update user statistics when a round is completed
DROP TRIGGER IF EXISTS update_user_stats_trigger ON rounds;
CREATE TRIGGER update_user_stats_trigger
    AFTER UPDATE ON rounds
    FOR EACH ROW
    WHEN (OLD.is_complete = false AND NEW.is_complete = true)
    EXECUTE FUNCTION update_user_statistics_for_round();

-- Trigger to update user statistics when round scores are inserted/updated
DROP TRIGGER IF EXISTS update_user_stats_from_scores_trigger ON round_scores;
CREATE TRIGGER update_user_stats_from_scores_trigger
    AFTER INSERT OR UPDATE ON round_scores
    FOR EACH ROW
    EXECUTE FUNCTION update_user_statistics_from_scores();

-- Trigger to calculate tournament results when a round is completed
DROP TRIGGER IF EXISTS calculate_tournament_results_trigger ON rounds;
CREATE TRIGGER calculate_tournament_results_trigger
    AFTER UPDATE ON rounds
    FOR EACH ROW
    WHEN (OLD.is_complete = false AND NEW.is_complete = true)
    EXECUTE FUNCTION calculate_tournament_results();

-- Trigger to recalculate tee box meters_total whenever tee box holes change
DROP TRIGGER IF EXISTS tee_box_holes_meters_total_trg ON tee_box_holes;
CREATE TRIGGER tee_box_holes_meters_total_trg
    AFTER INSERT OR UPDATE OR DELETE ON tee_box_holes
    FOR EACH ROW
    EXECUTE FUNCTION trg_update_tee_box_meters_total();


-- Trigger to handle membership identifiers (TYB ID and Membership Number)

-- Trigger for Account Updates
DROP TRIGGER IF EXISTS audit_accounts_trigger ON accounts;
CREATE TRIGGER audit_accounts_trigger
    AFTER UPDATE ON accounts
    FOR EACH ROW
    EXECUTE FUNCTION log_account_update_audit();

-- Trigger for Membership Updates
DROP TRIGGER IF EXISTS audit_account_memberships_trigger ON account_memberships;
CREATE TRIGGER audit_account_memberships_trigger
    AFTER UPDATE ON account_memberships
    FOR EACH ROW
    EXECUTE FUNCTION log_membership_update_audit();


-- Membership rows always carry the person's permanent membership number
DROP TRIGGER IF EXISTS trg_account_memberships_membership_number ON account_memberships;
CREATE TRIGGER trg_account_memberships_membership_number
    BEFORE INSERT ON account_memberships
    FOR EACH ROW
    EXECUTE FUNCTION assign_account_membership_number();

DROP TRIGGER IF EXISTS trg_account_memberships_release_number ON account_memberships;
CREATE TRIGGER trg_account_memberships_release_number
    AFTER DELETE ON account_memberships
    FOR EACH ROW
    EXECUTE FUNCTION release_membership_number_without_membership();

-- Membership number = "TYB/" + TYBID (see membership_number_from_tybid)
DROP TRIGGER IF EXISTS trg_accounts_membership_number_from_tybid ON accounts;
CREATE TRIGGER trg_accounts_membership_number_from_tybid
    BEFORE INSERT OR UPDATE OF tybid, membership_number ON accounts
    FOR EACH ROW
    EXECUTE FUNCTION membership_number_from_tybid();

DROP TRIGGER IF EXISTS trg_accounts_sync_membership_rows_number ON accounts;
CREATE TRIGGER trg_accounts_sync_membership_rows_number
    AFTER UPDATE OF membership_number ON accounts
    FOR EACH ROW
    EXECUTE FUNCTION sync_membership_rows_number();

DROP TRIGGER IF EXISTS trg_accounts_keep_tybid_permanent ON accounts;
CREATE TRIGGER trg_accounts_keep_tybid_permanent
    BEFORE UPDATE OF tybid ON accounts
    FOR EACH ROW
    EXECUTE FUNCTION keep_tybid_permanent();

DROP TRIGGER IF EXISTS trg_account_memberships_mirror_linked ON account_memberships;
CREATE TRIGGER trg_account_memberships_mirror_linked
    AFTER INSERT OR UPDATE OF membership_plan_id, status, start_date, end_date, renewal_date ON account_memberships
    FOR EACH ROW
    EXECUTE FUNCTION mirror_membership_to_linked_members();
