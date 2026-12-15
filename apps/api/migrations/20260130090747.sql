-- Create "tybid_counters" table
CREATE TABLE IF NOT EXISTS "tybid_counters" (
  "prefix" character(1) NOT NULL,
  "last_value" integer NOT NULL DEFAULT 0,
  PRIMARY KEY ("prefix")
);
