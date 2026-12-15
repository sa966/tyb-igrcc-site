-- Membership numbers become "TYB/" + TYBID (E118 -> TYB/E118), replacing the
-- random TYB000000000-style numbers; members sign in with them. The triggers
-- that keep them in step live in schema/03-functions.sql / 04-triggers.sql.
UPDATE "accounts"
SET "membership_number" = 'TYB/' || BTRIM("tybid")
WHERE "tybid" IS NOT NULL AND BTRIM("tybid") <> '' AND LENGTH(BTRIM("tybid")) <= 16
  AND "membership_number" IS DISTINCT FROM 'TYB/' || BTRIM("tybid");
UPDATE "account_memberships" m
SET "membership_number" = a."membership_number"
FROM "accounts" a
WHERE a."id" = m."account_id" AND a."membership_number" IS NOT NULL
  AND m."membership_number" IS DISTINCT FROM a."membership_number";
