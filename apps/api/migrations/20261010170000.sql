-- Modify "verification_tokens" table: count wrong OTP guesses so a code is burned after 5 failures
ALTER TABLE "verification_tokens" ADD COLUMN "attempts" integer NOT NULL DEFAULT 0;
-- Create "scheduled_job_runs" table: DB claims for background jobs so every uvicorn worker can run the loop but each unit of work happens once
CREATE TABLE "scheduled_job_runs" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "job_name" character varying(100) NOT NULL,
  "run_date" date NULL,
  "run_key" character varying(255) NULL,
  "claimed_at" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "scheduled_job_runs_job_name_run_date_key" UNIQUE ("job_name", "run_date"),
  CONSTRAINT "scheduled_job_runs_job_name_run_key_key" UNIQUE ("job_name", "run_key")
);
