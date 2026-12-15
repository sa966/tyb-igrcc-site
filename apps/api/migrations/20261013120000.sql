-- Repair jsonb values that were stored double-encoded (a JSON *string*
-- holding object/array text) by the old json codec. Only strings whose
-- content parses to an object or array are rewritten; genuine string values
-- and unparsable text are left untouched. Idempotent.
CREATE OR REPLACE FUNCTION pg_temp.tyb_try_jsonb(t text) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  RETURN t::jsonb;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$;
DO $$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT c.table_name, c.column_name
    FROM information_schema.columns c
    JOIN information_schema.tables t
      ON t.table_schema = c.table_schema AND t.table_name = c.table_name
    WHERE c.table_schema = 'public'
      AND c.data_type = 'jsonb'
      AND t.table_type = 'BASE TABLE'
  LOOP
    EXECUTE format(
      'UPDATE %I SET %I = pg_temp.tyb_try_jsonb(%I #>> ''{}'') '
      'WHERE jsonb_typeof(%I) = ''string'' '
      'AND jsonb_typeof(pg_temp.tyb_try_jsonb(%I #>> ''{}'')) IN (''object'', ''array'')',
      r.table_name, r.column_name, r.column_name, r.column_name, r.column_name
    );
  END LOOP;
END;
$$;
