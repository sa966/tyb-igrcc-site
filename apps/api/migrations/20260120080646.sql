-- Modify "rounds" table
ALTER TABLE "rounds" ADD COLUMN "skip_invitations" boolean NULL DEFAULT false;
