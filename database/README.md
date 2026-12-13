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

Do not use `root` in `.env`. Create a dedicated user and grant it access to the
`forum` database. Run these as a MariaDB admin:

```bash
sudo mariadb
```

```sql
CREATE DATABASE IF NOT EXISTS forum
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'forum'@'127.0.0.1' IDENTIFIED BY 'forum_password';
-- GUI clients and CLI tools that connect via the Unix socket authenticate as localhost.
CREATE USER IF NOT EXISTS 'forum'@'localhost' IDENTIFIED BY 'forum_password';

GRANT ALL PRIVILEGES ON forum.* TO 'forum'@'127.0.0.1';
GRANT ALL PRIVILEGES ON forum.* TO 'forum'@'localhost';
FLUSH PRIVILEGES;
```

`DB_USER` and `DB_PASSWORD` in `.env` must exactly match the user and password
you created here. For example, with the statement above:

```dotenv
DB_USER=forum
DB_PASSWORD=forum_password
```

A common failure is `ERROR 1045 (28000): Access denied for user 'root'@'localhost'`
(or `'forum'@'localhost'`). It means the password in `.env` does not match the
MariaDB account. You can fix it in the admin shell with:

```sql
ALTER USER 'forum'@'127.0.0.1' IDENTIFIED BY 'forum_password';
ALTER USER 'forum'@'localhost'  IDENTIFIED BY 'forum_password';
```

If you are certain the configured password is correct, check whether the client
is connecting with a different host identity. `127.0.0.1` is matched against
the `'...'@'127.0.0.1'` (or `'...'@'%'`) account, while socket connections are
matched against `'...'@'localhost'`.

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

### Upgrading an existing database

`schema.sql` now declares `topics.is_anonymous`. A database created before that
column existed keeps its old `topics` table, so every topic query fails with:

```
ERROR 1054 (42S22): Unknown column 'is_anonymous' in 'field list'
```

Apply the migration once against the existing database (it is safe to re-run):

```bash
mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p \
  "$DB_NAME" < database/migrations/001_add_topic_anonymity.sql
```

`schema.sql` also declares `users.email_confirmed`. On a database created before
that, apply the second migration too. It adds the column and marks every
existing user as confirmed, so nobody is locked out:

```bash
mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p \
  "$DB_NAME" < database/migrations/002_add_email_confirmed.sql
```

Dropping and recreating the database (the commands above) also picks the
columns up, but discards existing data.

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

The app loads `.env` when the database layer is imported. **Restart uvicorn
after changing `.env`**, otherwise the old values are still in use.

## 6. Test users and authentication in Swagger

Open `http://127.0.0.1:8000/docs`.

1. Register with `POST /api/auth/register`, or sign in with
   `POST /api/auth/login` using an email or username as `identifier`.
2. Copy the returned `access_token`, click **Authorize**, and paste the token.
   Swagger sends it as a Bearer token.
3. Use `GET /api/users/me` to read your profile. Update it with
   `PATCH /api/users/me`, change the password with `PUT /api/users/me/password`,
   or delete the account with `DELETE /api/users/me`.
4. `GET /api/users/{user_id}` returns full details only to that user or an
   admin. Admins can search users at `GET /api/admin/users` and manage roles,
   blocks, and account deletion under `/api/admin/users/{user_id}`.

The seed data includes an admin account `ana_admin` and all seed accounts use
the password `password123`. These are development credentials only; never use
them in a deployed environment.

Run the user/auth tests and check service-layer coverage with:

```bash
.venv/bin/pytest -q backend/tests
.venv/bin/pytest -q --cov=backend.services.user_service --cov-report=term-missing backend/tests
```

## Troubleshooting `/health` (503)

| Log message | Cause | Fix |
|---|---|---|
| `Access denied for user 'root'@'localhost' (using password: YES)` | `.env` uses `root` or a wrong password | Use the dedicated `forum` user (step 2) and restart uvicorn |
| `Access denied for user 'forum'@'127.0.0.1' (using password: NO)` | `.env` was not found or `DB_PASSWORD` is empty | Run uvicorn from the repo root so `.env` is found |
| `Unknown database 'forum'` | Schema was not created | Run step 3 |
| `Can't connect to ... server` | MariaDB not running | `sudo systemctl start mariadb` |
| `ModuleNotFoundError: No module named 'dotenv'` | `python-dotenv` not installed for uvicorn's interpreter | Install `-r backend/requirements.txt` in the same environment you start uvicorn from |

Reset: re-run step 3. The first command drops and recreates the database.
