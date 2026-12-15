-- Modify "round_participants" table
ALTER TABLE "round_participants" DROP CONSTRAINT "chk_participant_status", ADD CONSTRAINT "chk_participant_status" CHECK ((status)::text = ANY ((ARRAY['active'::character varying, 'invited'::character varying, 'declined'::character varying, 'completed'::character varying, 'withdrawn'::character varying])::text[]));
