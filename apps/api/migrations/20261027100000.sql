-- Two more repository requests, both reviewed by staff: 'join' (someone who
-- isn't in the repository asks to be added; there is no account yet) and
-- 'plan' (a member says their membership plan is wrong).
ALTER TABLE "member_change_requests" ALTER COLUMN "account_id" DROP NOT NULL;
ALTER TABLE "member_change_requests" DROP CONSTRAINT "chk_member_change_requests_kind";
ALTER TABLE "member_change_requests" ADD CONSTRAINT "chk_member_change_requests_kind"
    CHECK ("kind" IN ('profile', 'add_member', 'join', 'plan'));
ALTER TABLE "member_change_requests" ADD CONSTRAINT "chk_member_change_requests_account"
    CHECK ("kind" = 'join' OR "account_id" IS NOT NULL);
