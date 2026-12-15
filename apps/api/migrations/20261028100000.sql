-- Staff lock / unlock a member's repository profile. Unlocking marks the
-- profile requests that locked it as reopened (history kept) and clears the
-- staff lock; locking sets the staff lock.
ALTER TABLE "member_change_requests" ADD COLUMN "reopened_at" timestamptz NULL;
ALTER TABLE "accounts" ADD COLUMN "repository_locked" boolean NOT NULL DEFAULT false;
