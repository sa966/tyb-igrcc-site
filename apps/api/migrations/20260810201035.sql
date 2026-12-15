-- Modify "accounts" table
ALTER TABLE "accounts" ADD CONSTRAINT "accounts_account_type_check" CHECK ((account_type)::text = ANY ((ARRAY['golfer'::character varying, 'staff'::character varying, 'starter'::character varying, 'marshal'::character varying, 'admin'::character varying, 'dev'::character varying, 'guest'::character varying])::text[]));
