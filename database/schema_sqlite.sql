-- SQLite version of schema.sql, used for the dummy dev database only.
-- Differences from MariaDB: AUTOINCREMENT, inline best_reply FK (no ALTER ADD CONSTRAINT), no CREATE DATABASE/USE.
PRAGMA foreign_keys = ON;

CREATE TABLE users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name      VARCHAR(32)  NOT NULL,
    last_name       VARCHAR(32)  NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    username        VARCHAR(16)  NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    role            VARCHAR(10)  NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    is_blocked      BOOLEAN      NOT NULL DEFAULT 0,
    profile_picture VARCHAR(255) NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE topics (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    author_id     INTEGER      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title         VARCHAR(128) NOT NULL,
    content       TEXT         NOT NULL,
    is_locked     BOOLEAN      NOT NULL DEFAULT 0,
    is_private    BOOLEAN      NOT NULL DEFAULT 0,
    best_reply_id INTEGER      NULL REFERENCES replies(id) ON DELETE SET NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE replies (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id   INTEGER  NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    author_id  INTEGER  NOT NULL REFERENCES users(id)  ON DELETE CASCADE,
    content    TEXT     NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE reply_votes (
    user_id  INTEGER NOT NULL REFERENCES users(id)   ON DELETE CASCADE,
    reply_id INTEGER NOT NULL REFERENCES replies(id) ON DELETE CASCADE,
    value    TINYINT NOT NULL CHECK (value IN (1, -1)),
    PRIMARY KEY (user_id, reply_id)
);

CREATE TABLE topic_members (
    topic_id INTEGER     NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    user_id  INTEGER     NOT NULL REFERENCES users(id)  ON DELETE CASCADE,
    status   VARCHAR(10) NOT NULL DEFAULT 'invited' CHECK (status IN ('invited', 'accepted')),
    PRIMARY KEY (topic_id, user_id)
);

CREATE TABLE tags (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         VARCHAR(16) NOT NULL UNIQUE,
    status       VARCHAR(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved')),
    requested_by INTEGER     NULL REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE topic_tags (
    topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tags(id)   ON DELETE CASCADE,
    PRIMARY KEY (topic_id, tag_id)
);

CREATE INDEX idx_topics_created ON topics(created_at);
CREATE INDEX idx_replies_topic  ON replies(topic_id);
