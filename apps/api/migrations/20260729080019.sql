-- Modify "tee_times" table
ALTER TABLE "tee_times" ADD COLUMN "name" character varying(255) NULL, ADD COLUMN "category" character varying(50) NOT NULL DEFAULT 'regular', ADD COLUMN "is_system_generated" boolean NULL DEFAULT false, ADD COLUMN "is_manual_override" boolean NULL DEFAULT false;
