-- Some Android devices report OS/build versions longer than 50 characters,
-- which made push-token registration fail.
ALTER TABLE "device_tokens"
  ALTER COLUMN "app_version" TYPE VARCHAR(255),
  ALTER COLUMN "build_version" TYPE VARCHAR(255),
  ALTER COLUMN "os_name" TYPE VARCHAR(255),
  ALTER COLUMN "os_version" TYPE VARCHAR(255);
