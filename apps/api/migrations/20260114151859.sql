-- Create "audit_logs" table
CREATE TABLE "audit_logs" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "table_name" character varying(100) NOT NULL,
  "record_id" uuid NOT NULL,
  "operation" character varying(20) NOT NULL,
  "old_data" jsonb NULL,
  "new_data" jsonb NULL,
  "changed_by" uuid NULL,
  "changed_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id")
);
-- Create index "idx_audit_logs_changed_at" to table: "audit_logs"
CREATE INDEX "idx_audit_logs_changed_at" ON "audit_logs" ("changed_at" DESC);
-- Create index "idx_audit_logs_table_record" to table: "audit_logs"
CREATE INDEX "idx_audit_logs_table_record" ON "audit_logs" ("table_name", "record_id");
