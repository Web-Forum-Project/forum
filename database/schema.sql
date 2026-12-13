-- MariaDB schema (target database). Run: mariadb -u root -p < database/schema.sql
CREATE DATABASE IF NOT EXISTS forum CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE forum;

CREATE TABLE users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    first_name      VARCHAR(32)  NOT NULL,
    last_name       VARCHAR(32)  NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    username        VARCHAR(16)  NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    role            VARCHAR(10)  NOT NULL DEFAULT 'user',
    is_blocked      BOOLEAN      NOT NULL DEFAULT FALSE,
    email_confirmed BOOLEAN      NOT NULL DEFAULT FALSE,
    profile_picture VARCHAR(255) NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_user_role CHECK (role IN ('user', 'admin'))
);

CREATE TABLE topics (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    author_id     INT          NOT NULL,
    title         VARCHAR(128) NOT NULL,
    content       TEXT         NOT NULL,
    is_locked     BOOLEAN      NOT NULL DEFAULT FALSE,
    is_private    BOOLEAN      NOT NULL DEFAULT FALSE,
    is_anonymous  BOOLEAN      NOT NULL DEFAULT FALSE,
    best_reply_id INT          NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_topics_author FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE replies (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    topic_id   INT      NOT NULL,
    author_id  INT      NOT NULL,
    content    TEXT     NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_replies_topic  FOREIGN KEY (topic_id)  REFERENCES topics(id) ON DELETE CASCADE,
    CONSTRAINT fk_replies_author FOREIGN KEY (author_id) REFERENCES users(id)  ON DELETE CASCADE
);

-- topics and replies reference each other, so this FK is added afterwards
ALTER TABLE topics
    ADD CONSTRAINT fk_topics_best_reply FOREIGN KEY (best_reply_id) REFERENCES replies(id) ON DELETE SET NULL;

CREATE TABLE reply_votes (
    user_id  INT     NOT NULL,
    reply_id INT     NOT NULL,
    value    TINYINT NOT NULL,
    PRIMARY KEY (user_id, reply_id),
    CONSTRAINT chk_vote_value CHECK (value IN (1, -1)),
    CONSTRAINT fk_votes_user  FOREIGN KEY (user_id)  REFERENCES users(id)   ON DELETE CASCADE,
    CONSTRAINT fk_votes_reply FOREIGN KEY (reply_id) REFERENCES replies(id) ON DELETE CASCADE
);

CREATE TABLE topic_members (
    topic_id INT         NOT NULL,
    user_id  INT         NOT NULL,
    status   VARCHAR(10) NOT NULL DEFAULT 'invited',
    PRIMARY KEY (topic_id, user_id),
    CONSTRAINT chk_member_status CHECK (status IN ('invited', 'accepted')),
    CONSTRAINT fk_members_topic FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE CASCADE,
    CONSTRAINT fk_members_user  FOREIGN KEY (user_id)  REFERENCES users(id)  ON DELETE CASCADE
);

CREATE TABLE tags (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(16) NOT NULL UNIQUE,
    status       VARCHAR(10) NOT NULL DEFAULT 'pending',
    requested_by INT         NULL,
    CONSTRAINT chk_tag_status CHECK (status IN ('pending', 'approved')),
    CONSTRAINT fk_tags_user FOREIGN KEY (requested_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE topic_tags (
    topic_id INT NOT NULL,
    tag_id   INT NOT NULL,
    PRIMARY KEY (topic_id, tag_id),
    CONSTRAINT fk_tt_topic FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE CASCADE,
    CONSTRAINT fk_tt_tag   FOREIGN KEY (tag_id)   REFERENCES tags(id)   ON DELETE CASCADE
);

CREATE INDEX idx_topics_created ON topics(created_at);
CREATE INDEX idx_replies_topic  ON replies(topic_id);
