-- Modify "accounts" table
ALTER TABLE "accounts" ADD COLUMN "tybid" character varying(20) NULL, ADD CONSTRAINT "accounts_tybid_key" UNIQUE ("tybid");
