#!/bin/bash

set -euo pipefail

ENV_NAME=${1:-local}
TOURNAMENT_ID=${2:-}
PROJECT_NAME=$(basename "$(pwd)" | tr '[:upper:]' '[:lower:]')

if [ -z "$TOURNAMENT_ID" ]; then
  echo "❌ tournamentID is required."
  echo "Usage: make clear-tournament-scores env=<env> tournamentID=<uuid>"
  exit 1
fi

for env_file in .envs/$ENV_NAME/.env.*; do
  if [ -f "$env_file" ]; then
    set -a
    source "$env_file"
    set +a
  fi
done

DB_HOST=${DB_HOST:-database}
DB_USER=${DB_USER:-postgres}
DB_NAME=${DB_NAME:-golfapp}

echo "🧹 Clearing tournament score state"
echo "   env: $ENV_NAME"
echo "   tournament_id: $TOURNAMENT_ID"

docker compose -p "$PROJECT_NAME-$ENV_NAME" exec -T "$DB_HOST" \
  psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" -v tournament_id="$TOURNAMENT_ID" <<'SQL'
DO $$
DECLARE
  v_tournament_id uuid := :'tournament_id';
  v_round_scores_deleted bigint := 0;
  v_round_events_deleted bigint := 0;
  v_round_audits_deleted bigint := 0;
  v_tournament_events_deleted bigint := 0;
  v_tournament_audits_deleted bigint := 0;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM tournaments t WHERE t.id = v_tournament_id) THEN
    RAISE EXCEPTION 'Tournament % not found', v_tournament_id;
  END IF;

  DELETE FROM round_scores rs
  USING tournament_rounds tr
  WHERE tr.tournament_id = v_tournament_id
    AND rs.round_id = tr.round_id;
  GET DIAGNOSTICS v_round_scores_deleted = ROW_COUNT;

  DELETE FROM round_score_events rse
  USING tournament_rounds tr
  WHERE tr.tournament_id = v_tournament_id
    AND rse.round_id = tr.round_id;
  GET DIAGNOSTICS v_round_events_deleted = ROW_COUNT;

  DELETE FROM round_score_audit_logs rsal
  USING tournament_rounds tr
  WHERE tr.tournament_id = v_tournament_id
    AND rsal.round_id = tr.round_id;
  GET DIAGNOSTICS v_round_audits_deleted = ROW_COUNT;

  DELETE FROM tournament_score_events tse
  WHERE tse.tournament_id = v_tournament_id;
  GET DIAGNOSTICS v_tournament_events_deleted = ROW_COUNT;

  DELETE FROM tournament_score_audit_logs tsal
  WHERE tsal.tournament_id = v_tournament_id;
  GET DIAGNOSTICS v_tournament_audits_deleted = ROW_COUNT;

  RAISE NOTICE 'Cleared tournament %', v_tournament_id;
  RAISE NOTICE 'round_scores deleted: %', v_round_scores_deleted;
  RAISE NOTICE 'round_score_events deleted: %', v_round_events_deleted;
  RAISE NOTICE 'round_score_audit_logs deleted: %', v_round_audits_deleted;
  RAISE NOTICE 'tournament_score_events deleted: %', v_tournament_events_deleted;
  RAISE NOTICE 'tournament_score_audit_logs deleted: %', v_tournament_audits_deleted;
END $$;
SQL

echo "✅ Tournament score state cleared."
