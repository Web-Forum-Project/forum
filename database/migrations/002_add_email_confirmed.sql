-- Add users.email_confirmed to a database that was created before the column
-- existed. A fresh install does not need this file: database/schema.sql
-- already declares the column in CREATE TABLE users.
--
-- Run once against an existing database:
--
--   mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p \
--     "$DB_NAME" < database/migrations/002_add_email_confirmed.sql
--
-- Existing users are marked as confirmed, so nobody gets locked out.
-- IF NOT EXISTS makes the migration safe to run twice.
USE forum;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS email_confirmed BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE users SET email_confirmed = TRUE;
