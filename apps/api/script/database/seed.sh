#!/bin/bash

set -e

ENV_NAME=${1:-local}
MODE=${2:-safe} # 'safe' (no truncate) or 'reset' (truncate then seed)
FORCE=true      # Always non-interactive
PROJECT_NAME=$(basename "$(pwd)" | tr '[:upper:]' '[:lower:]')
SEED_FILE="/schema/05-seeds.sql"

echo "🌱 Attempting to seed database for environment: $ENV_NAME"

if [ "$ENV_NAME" = "prod" ]; then
	echo "⚠️  WARNING: Seeding production database!"
	echo "⚠️  Make sure you know what you're doing!"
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

check_data_exists() {
	echo "🔍 Checking if database has existing data..."

	local seed_result=$(docker compose -p "$PROJECT_NAME-$ENV_NAME" exec -T "$DB_HOST" psql -U "$DB_USER" -d "$DB_NAME" -c "SET app.env = '$ENV_NAME';" -f "$SEED_FILE" 2>&1)

	if echo "$seed_result" | grep -q "duplicate key value violates unique constraint"; then
		echo "📊 Found existing data (duplicate key errors detected)"
		return 0
	elif echo "$seed_result" | grep -q "INSERT 0"; then
		echo "📊 Database appears to have been seeded successfully"
		return 1
	else
		echo "⚠️  Could not determine data status from seeding attempt"
		return 0
	fi
}

truncate_all() {
	echo "🗑️  Truncating all tables for environment: $ENV_NAME..."

	docker compose -p "$PROJECT_NAME-$ENV_NAME" exec -T "$DB_HOST" psql -U "$DB_USER" -d "$DB_NAME" -c "
        SET session_replication_role = replica;
        
        DO \$\$
        DECLARE
            r RECORD;
            sql_cmd TEXT;
        BEGIN
            sql_cmd := 'TRUNCATE TABLE ';
            
            FOR r IN 
                SELECT tablename 
                FROM pg_tables 
                WHERE schemaname = 'public' 
                AND tablename NOT LIKE 'pg_%'
                ORDER BY tablename
            LOOP
                sql_cmd := sql_cmd || r.tablename || ', ';
            END LOOP;
            
            IF sql_cmd != 'TRUNCATE TABLE ' THEN
                sql_cmd := rtrim(sql_cmd, ', ');
                sql_cmd := sql_cmd || ' CASCADE;';
                EXECUTE sql_cmd;
            END IF;
        END \$\$;
        
        SET session_replication_role = DEFAULT;
    "
}

seed_database() {
	echo "🌱 Seeding database..."
	docker compose -p "$PROJECT_NAME-$ENV_NAME" exec -T "$DB_HOST" psql -U "$DB_USER" -d "$DB_NAME" -c "SET app.env = '$ENV_NAME';" -f "$SEED_FILE"
}

confirm_truncate() {
	echo ""
	echo "⚠️  WARNING: This will DELETE ALL DATA in the database!"
	echo "📊 Tables that will be truncated:"

	docker compose -p "$PROJECT_NAME-$ENV_NAME" exec -T "$DB_HOST" psql -U "$DB_USER" -d "$DB_NAME" -t -c "
        SELECT '  - ' || tablename 
        FROM pg_tables 
        WHERE schemaname = 'public' 
        AND tablename NOT LIKE 'pg_%'
        ORDER BY tablename;
    " 2>/dev/null || echo "  (Could not retrieve table list)"

	echo ""
	echo "🤔 Are you sure you want to continue? (yes/no)"
	read -r response

	case "$response" in
	[yY] | [yY][eE][sS])
		echo "✅ Proceeding with truncation..."
		return 0
		;;
	*)
		echo "❌ Operation cancelled by user"
		exit 1
		;;
	esac
}

case "$MODE" in
reset)
	echo "🧹 Mode: reset (truncate then seed)"
	truncate_all
	seed_database
	echo "✅ Database truncated and reseeded (non-interactive)."
	;;
safe | *)
	echo "🛡️  Mode: safe (seed only, no truncate)"
	seed_database
	echo "✅ Seed completed without truncation or prompts."
	;;
esac
