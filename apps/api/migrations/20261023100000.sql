-- Feature flags (System Settings -> Feature flags) are evaluated per phone.
-- feature_flag_devices remembers which account last signed in on a phone, so
-- "specific players" and "account types" targeting also works on the
-- signed-out screens; feature_flag_assignments records which arm (variant,
-- on or off) each phone landed in, for the results page.
CREATE TABLE IF NOT EXISTS "feature_flag_devices" (
    "bucket_id" VARCHAR(64) PRIMARY KEY,
    "account_id" UUID REFERENCES "accounts"("id") ON DELETE SET NULL,
    "platform" VARCHAR(16),
    "app_version" VARCHAR(32),
    "first_seen_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "last_seen_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS "idx_feature_flag_devices_account" ON "feature_flag_devices" ("account_id");

CREATE TABLE IF NOT EXISTS "feature_flag_assignments" (
    "flag_key" VARCHAR(50) NOT NULL,
    "bucket_id" VARCHAR(64) NOT NULL REFERENCES "feature_flag_devices"("bucket_id") ON DELETE CASCADE,
    "arm" VARCHAR(50) NOT NULL,
    "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY ("flag_key", "bucket_id")
);
