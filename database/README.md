# Database setup (MariaDB)

This project uses MariaDB only. SQLite files are not used.

## 1. Create `.env`

```bash
cp .env.example .env
# edit .env with your local MariaDB credentials
```

`.env` is git-ignored. The app loads it from the repository root when the DB
layer is imported; variables already exported in the shell take precedence.

## 2. Create the database user (once)

Run as a MariaDB admin:

```bash
sudo mariadb
```

```sql
CREATE DATABASE IF NOT EXISTS forum
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'forum'@'127.0.0.1' IDENTIFIED BY 'forum_password';
GRANT ALL PRIVILEGES ON forum.* TO 'forum'@'127.0.0.1';
FLUSH PRIVILEGES;
```

`DB_NAME` must remain `forum` because `database/schema.sql` creates that
database name.

## 3. Create schema and seed data

From the repository root:

```bash
set -a
source .env
set +a

mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p \
  -e "DROP DATABASE IF EXISTS \`$DB_NAME\`;"

mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p \
  < database/schema.sql

mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p "$DB_NAME" \
  < database/seed.sql
```

The user needs `CREATE`, `DROP` and `ALTER` privileges on `forum.*`; the
`GRANT ALL` above covers this. Alternatively, run the SQL as `root`:

```bash
sudo mariadb -e "DROP DATABASE IF EXISTS forum;"
sudo mariadb < database/schema.sql
sudo mariadb forum < database/seed.sql
```

## 4. Verify

```bash
mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p "$DB_NAME" \
  -e "SELECT COUNT(*) AS users FROM users;"
```

Expected after seed: 6 users, 8 topics, 16 replies.

## 5. Run the API

From the repository root, in a shell where the `.env` variables have been
exported:

```bash
set -a
source .env
set +a

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
uvicorn backend.main:app --reload
```

`GET http://127.0.0.1:8000/health` should return
`{"status":"ok","database":"ok"}`. If the database is unavailable the endpoint
returns HTTP 503.

## Reset

Re-run step 3. The first command drops and recreates the database.
