-- Playing handicap keeps its decimals (24.7 stays 24.7). Whole numbers already
-- stored are unchanged by the type change.
ALTER TABLE "tournament_registrations" ALTER COLUMN "playing_handicap" TYPE numeric(6,2);
