-- Restrict who may enter a tournament. 'all' keeps the previous behaviour of
-- open entry; the CHECK keeps the column from drifting to a fourth value that
-- no code path knows how to evaluate.
ALTER TABLE "tournaments" ADD COLUMN "participation_type" character varying(30) NOT NULL DEFAULT 'all', ADD CONSTRAINT "tournaments_participation_type_check" CHECK ("participation_type" IN ('all', 'members_only', 'non_members_only'));