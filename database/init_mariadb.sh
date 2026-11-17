#!/usr/bin/env bash
# Create the forum database and load schema + seed data (MariaDB only).
#
# Usage:
#   DB_USER=root DB_PASSWORD=secret ./database/init_mariadb.sh
#
# WARNING: drops and recreates the configured database.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"
DB_USER="${DB_USER:-root}"
DB_PASSWORD="${DB_PASSWORD:-}"
DB_NAME="${DB_NAME:-forum}"

if [[ "$DB_NAME" != "forum" ]]; then
    echo "database/schema.sql creates and uses the database name 'forum'." >&2
    echo "Set DB_NAME=forum (or edit schema.sql) before running this script." >&2
    exit 1
fi

if command -v mariadb >/dev/null 2>&1; then
    CLIENT="mariadb"
elif command -v mysql >/dev/null 2>&1; then
    CLIENT="mysql"
else
    echo "MariaDB/MySQL client not found. Install mariadb-client first." >&2
    exit 1
fi

CONN=(--host="$DB_HOST" --port="$DB_PORT" --user="$DB_USER" --protocol=TCP --default-character-set=utf8mb4)
if [[ -n "$DB_PASSWORD" ]]; then
    export MYSQL_PWD="$DB_PASSWORD"
fi

echo "Recreating database '$DB_NAME' on $DB_HOST:$DB_PORT ..."
"$CLIENT" "${CONN[@]}" -e "DROP DATABASE IF EXISTS \`$DB_NAME\`;"
"$CLIENT" "${CONN[@]}" < "$SCRIPT_DIR/schema.sql"
"$CLIENT" "${CONN[@]}" "$DB_NAME" < "$SCRIPT_DIR/seed.sql"

echo "Database '$DB_NAME' is ready."
"$CLIENT" "${CONN[@]}" "$DB_NAME" -e \
    "SELECT (SELECT COUNT(*) FROM users) AS users, (SELECT COUNT(*) FROM topics) AS topics, (SELECT COUNT(*) FROM replies) AS replies;"
