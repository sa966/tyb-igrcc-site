-- Create "device_tokens" table
CREATE TABLE IF NOT EXISTS "device_tokens" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "account_id" uuid NOT NULL,
  "session_id" uuid NULL,
  "installation_id" character varying(150) NOT NULL,
  "push_token" text NOT NULL,
  "platform" character varying(20) NOT NULL,
  "provider" character varying(30) NULL,
  "token_type" character varying(30) NOT NULL DEFAULT 'push',
  "app_version" character varying(50) NULL,
  "build_version" character varying(50) NULL,
  "device_name" character varying(255) NULL,
  "device_model" character varying(255) NULL,
  "os_name" character varying(50) NULL,
  "os_version" character varying(50) NULL,
  "manufacturer" character varying(100) NULL,
  "is_physical_device" boolean NULL DEFAULT true,
  "metadata" jsonb NULL,
  "is_active" boolean NULL DEFAULT true,
  "last_used_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "last_validated_at" timestamptz NULL,
  "invalidated_at" timestamptz NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "device_tokens_account_id_installation_id_token_type_key" UNIQUE ("account_id", "installation_id", "token_type"),
  CONSTRAINT "device_tokens_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "fk_device_tokens_session_id" FOREIGN KEY ("session_id") REFERENCES "sessions" ("id") ON UPDATE NO ACTION ON DELETE SET NULL
);
-- Create index "idx_device_tokens_account_id" to table: "device_tokens"
CREATE INDEX IF NOT EXISTS "idx_device_tokens_account_id" ON "device_tokens" ("account_id");
-- Create index "idx_device_tokens_active" to table: "device_tokens"
CREATE INDEX IF NOT EXISTS "idx_device_tokens_active" ON "device_tokens" ("is_active", "platform", "token_type");
-- Create index "idx_device_tokens_session_id" to table: "device_tokens"
CREATE INDEX IF NOT EXISTS "idx_device_tokens_session_id" ON "device_tokens" ("session_id");
-- Create "notification_deliveries" table
CREATE TABLE IF NOT EXISTS "notification_deliveries" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "notification_id" uuid NULL,
  "account_id" uuid NOT NULL,
  "device_token_id" uuid NULL,
  "channel" character varying(20) NOT NULL,
  "provider" character varying(30) NULL,
  "status" character varying(20) NOT NULL DEFAULT 'pending',
  "provider_message_id" character varying(255) NULL,
  "error_message" text NULL,
  "payload" jsonb NULL,
  "sent_at" timestamptz NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "notification_deliveries_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "notification_deliveries_device_token_id_fkey" FOREIGN KEY ("device_token_id") REFERENCES "device_tokens" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "notification_deliveries_notification_id_fkey" FOREIGN KEY ("notification_id") REFERENCES "notifications" ("id") ON UPDATE NO ACTION ON DELETE CASCADE
);
-- Create index "idx_notification_deliveries_account_id" to table: "notification_deliveries"
CREATE INDEX IF NOT EXISTS "idx_notification_deliveries_account_id" ON "notification_deliveries" ("account_id");
-- Create index "idx_notification_deliveries_notification_id" to table: "notification_deliveries"
CREATE INDEX IF NOT EXISTS "idx_notification_deliveries_notification_id" ON "notification_deliveries" ("notification_id");
-- Create index "idx_notification_deliveries_status" to table: "notification_deliveries"
CREATE INDEX IF NOT EXISTS "idx_notification_deliveries_status" ON "notification_deliveries" ("status", "created_at" DESC);
