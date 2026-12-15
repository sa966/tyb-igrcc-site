-- The website CMS password: one row, hash only (set from the admin).
CREATE TABLE "website_cms_access" (
  "id" smallint NOT NULL DEFAULT 1,
  "password_hash" text NOT NULL,
  "updated_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_by" uuid NULL,
  PRIMARY KEY ("id"),
  CONSTRAINT "website_cms_access_updated_by_fkey" FOREIGN KEY ("updated_by") REFERENCES "accounts" ("id") ON UPDATE NO ACTION ON DELETE SET NULL,
  CONSTRAINT "website_cms_access_id_check" CHECK (id = 1)
);
