-- Add topics.is_anonymous to a database that was created before the column
-- existed. A fresh install does not need this file: database/schema.sql
-- already declares the column in CREATE TABLE topics.
--
-- Run once against an existing database:
--
--   mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p \
--     "$DB_NAME" < database/migrations/001_add_topic_anonymity.sql
--
-- Without it, every topic query fails with:
--   ERROR 1054 (42S22): Unknown column 'is_anonymous' in 'field list'
--
-- IF NOT EXISTS makes the migration safe to run twice.
USE forum;

ALTER TABLE topics
    ADD COLUMN IF NOT EXISTS is_anonymous BOOLEAN NOT NULL DEFAULT FALSE;
