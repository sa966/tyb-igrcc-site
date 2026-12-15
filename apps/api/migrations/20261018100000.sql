-- Session log: which phone / app version each sign-in came from, so one
-- phone holds one account at a time and staff can sign a device out.
ALTER TABLE "sessions" ADD COLUMN "device_id" text NULL, ADD COLUMN "device_name" text NULL, ADD COLUMN "app_version" character varying(32) NULL, ADD COLUMN "platform" character varying(16) NULL;
CREATE INDEX "idx_sessions_active_device" ON "sessions" ("device_id") WHERE ((status)::text = 'active'::text) AND (device_id IS NOT NULL);
