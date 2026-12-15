-- Members correct their own details and add family members / colleagues from
-- the public repository. Nothing applies until staff approve it, so every
-- submission is a row here.
CREATE TABLE "member_change_requests" (
    "id" UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    -- The member the request is about (for 'add_member', the main member).
    "account_id" UUID NOT NULL REFERENCES "accounts"("id") ON DELETE CASCADE,
    "kind" VARCHAR(20) NOT NULL,
    "changes" JSONB NOT NULL,
    "photo_url" TEXT,
    "contact" VARCHAR(255),
    "status" VARCHAR(20) NOT NULL DEFAULT 'pending',
    "review_note" TEXT,
    "reviewed_by" UUID REFERENCES "accounts"("id") ON DELETE SET NULL,
    "reviewed_at" TIMESTAMP WITH TIME ZONE,
    -- For an approved 'add_member', the account it created.
    "created_account_id" UUID REFERENCES "accounts"("id") ON DELETE SET NULL,
    "created_at" TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "chk_member_change_requests_kind" CHECK ("kind" IN ('profile', 'add_member')),
    CONSTRAINT "chk_member_change_requests_status" CHECK ("status" IN ('pending', 'approved', 'rejected'))
);
CREATE INDEX "idx_member_change_requests_status" ON "member_change_requests" ("status", "created_at");
CREATE INDEX "idx_member_change_requests_account_id" ON "member_change_requests" ("account_id");

-- A family member / colleague belongs to a main member: their Membership ID is
-- the main member's plus /N (TYB/A189/1) and their membership follows the main
-- member's. joined_date is a staff-approved correction of the date the member
-- joined; when empty, the first membership year is used.
ALTER TABLE "accounts"
    ADD COLUMN "primary_account_id" UUID REFERENCES "accounts"("id") ON DELETE SET NULL,
    ADD COLUMN "member_relationship" VARCHAR(40),
    ADD COLUMN "joined_date" DATE;
CREATE INDEX "idx_accounts_primary_account_id" ON "accounts" ("primary_account_id") WHERE "primary_account_id" IS NOT NULL;

-- A Membership ID never changes once issued: it can be given, or cleared (an
-- anonymised or merged-away account), but not swapped for another. The one
-- deliberate exception (an account merge adopting the legacy ID) sets
-- tyb.allow_tybid_change for its transaction.
CREATE OR REPLACE FUNCTION keep_tybid_permanent()
RETURNS trigger AS $$
BEGIN
    IF OLD.tybid IS NOT NULL AND BTRIM(OLD.tybid) <> ''
        AND NEW.tybid IS NOT NULL AND BTRIM(NEW.tybid) <> ''
        AND NEW.tybid IS DISTINCT FROM OLD.tybid
        AND COALESCE(current_setting('tyb.allow_tybid_change', true), '') <> 'on' THEN
        RAISE EXCEPTION 'Membership ID % cannot be changed to %', OLD.tybid, NEW.tybid;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER "trg_accounts_keep_tybid_permanent"
    BEFORE UPDATE OF "tybid" ON "accounts"
    FOR EACH ROW
    EXECUTE FUNCTION keep_tybid_permanent();

-- A main member's membership rows are mirrored onto their family members /
-- colleagues (same plan, period and status; mirrored_from points at the main
-- member's row), so everything that checks "is this person a member" treats
-- them alike without special cases. Unpaid checkouts aren't mirrored.
ALTER TABLE "account_memberships"
    ADD COLUMN "mirrored_from" UUID REFERENCES "account_memberships"("id") ON DELETE CASCADE;
CREATE INDEX "idx_account_memberships_mirrored_from" ON "account_memberships" ("mirrored_from") WHERE "mirrored_from" IS NOT NULL;

CREATE OR REPLACE FUNCTION mirror_membership_to_linked_members()
RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        UPDATE account_memberships
        SET membership_plan_id = NEW.membership_plan_id, status = NEW.status,
            start_date = NEW.start_date, end_date = NEW.end_date,
            renewal_date = NEW.renewal_date, updated_at = CURRENT_TIMESTAMP
        WHERE mirrored_from = NEW.id;
    END IF;
    IF LOWER(COALESCE(NEW.status, '')) <> 'pending' THEN
        INSERT INTO account_memberships (account_id, membership_plan_id, membership_number, status, start_date, end_date, renewal_date, mirrored_from)
        SELECT d.id, NEW.membership_plan_id, COALESCE(d.membership_number, 'PENDING'), NEW.status, NEW.start_date, NEW.end_date, NEW.renewal_date, NEW.id
        FROM accounts d
        WHERE d.primary_account_id = NEW.account_id
          AND NOT EXISTS (SELECT 1 FROM account_memberships m WHERE m.mirrored_from = NEW.id AND m.account_id = d.id);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER "trg_account_memberships_mirror_linked"
    AFTER INSERT OR UPDATE OF "membership_plan_id", "status", "start_date", "end_date", "renewal_date" ON "account_memberships"
    FOR EACH ROW
    EXECUTE FUNCTION mirror_membership_to_linked_members();
