-- Staff can mark a member's email verified (e.g. confirmed by phone when the
-- code email never arrives); it is logged in the contact change log.
ALTER TABLE "account_contact_audit" DROP CONSTRAINT "chk_account_contact_audit_field";
ALTER TABLE "account_contact_audit" ADD CONSTRAINT "chk_account_contact_audit_field" CHECK ((field)::text = ANY ((ARRAY['email'::character varying, 'phone_number'::character varying, 'email_verified'::character varying])::text[]));
