# Forum

[![CI](https://github.com/Web-Forum-Project/forum/actions/workflows/ci.yml/badge.svg)](https://github.com/Web-Forum-Project/forum/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/framework-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![MariaDB](https://img.shields.io/badge/database-MariaDB-003545.svg)](https://mariadb.org/)

## Overview

A discussion forum for asking questions and sharing answers. Visitors can browse
topics and replies without an account; registered members can start discussions,
answer other people's questions, vote on replies, and manage their own profile.
Private and anonymous discussions let people talk without publishing everything,
while admins get a moderation panel for the community.

The project is a full-stack application: a **FastAPI** REST API backed by
**MariaDB**, plus a server-rendered, single-page frontend built with **Jinja2,
vanilla JavaScript and CSS** — no frontend framework and no build step.

## Features

- **Accounts and authentication** — register, log in with an email or username,
  and receive a signed JWT access token. Passwords are hashed with bcrypt.
- **Email confirmation** — registering sends a confirmation link (valid for 24
  hours); login is refused until the email is confirmed. In development the
  "email" is written to the server log, so the link can be copied from the
  terminal.
- **Public browsing** — read the discussion feed, open a topic and its replies
  without signing in. Write actions require authentication.
- **Home page** — totals of members, discussions and replies, plus the top 10
  members by like/dislike ratio on their replies.
- **Search, sort and paging** — search topic titles and content (not replies),
  sort by newest or by most replies, and page through the feed. The API also
  lists the ten most-replied-to and ten newest topics.
- **Discussions** — create, edit and delete topics, with title/content length
  rules enforced on both the client and the API.
- **Best reply** — a topic's author marks one reply as the best answer; it is
  highlighted in the thread.
- **Locking** — admins lock or unlock a topic; a locked topic stays readable but
  accepts no new replies.
- **Replies and voting** — reply to open topics, edit or delete your own replies,
  and upvote/downvote other members' replies. One vote per member per reply;
  voting again switches the vote. Reply lists are paginated.
- **Private topics** — visible only to the author, admins and invited members.
  Authors invite members by search, members accept or reject invitations,
  pending invitations can be withdrawn, authors remove members, and members can
  leave.
- **Anonymous topics** — hide the author's identity from everyone except the
  author and admins.
- **Tags** — topics are tagged with 1–8 approved tags, and the feed can be filtered
  by tag. Members request new tags; admins approve or reject requests and add,
  rename or delete tags.
- **Profiles** — view and update your details, change your password, and delete
  your own account. "My activity" lists your own topics and replies, and you
  can open the replies of any member (only those in topics you can see).
- **Administration** — search members by name, username, email or ID; promote
  and demote users; block/unblock accounts (blocked members cannot post); delete
  accounts; lock topics; delete any topic or reply; manage topic privacy and
  members; and manage tags. A last-active-admin guard prevents locking everyone out of the panel.
- **Member directory** — a public-fields-only member search used by the
  invitation flow, which never exposes emails or roles.
- **Consistent API errors** — every expected failure returns a JSON body with a
  machine-readable `code` (`not_authenticated`, `topic_locked`, `email_taken`,
  `last_active_admin`, …), and validation errors share one shape.
- **Health check** — `GET /health` verifies the API *and* its database
  connection, returning HTTP 503 when MariaDB is unreachable.

## Technologies Used

- **Python 3.13** and **FastAPI** with **Uvicorn**
- **MariaDB 11** accessed through raw SQL (`mariadb` connector, qmark
  placeholders, no ORM)
- **Pydantic v2** request/response models
- **PyJWT** for access tokens and **bcrypt** for password hashing
- **Jinja2** templates with hand-written **HTML, CSS and JavaScript**
- **pytest** with **pytest-cov** and **httpx** for the test suite
- **GitHub Actions** for CI (MariaDB service, schema/seed load, tests, smoke
  test)

## Installation

### Prerequisites

- Python 3.13 (3.11+ should work)
- MariaDB 11 (a local server or Docker)
- MariaDB client development headers, required to build the Python driver on
  Linux: `sudo apt-get install libmariadb-dev`

### 1. Clone the repository

```bash
git clone git@github.com:Web-Forum-Project/forum.git
cd forum
```

### 2. Configure the environment

```bash
cp .env.example .env            # macOS / Linux
```

```powershell
Copy-Item .env.example .env     # Windows (PowerShell)
```

Edit `.env` so `DB_USER` and `DB_PASSWORD` match the MariaDB account you create
in the next step. Generate a stable token secret:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

and put the result in `JWT_SECRET`. Without it, the app generates a random
secret at startup and every restart invalidates all existing tokens.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DB_HOST` | `127.0.0.1` | MariaDB host |
| `DB_PORT` | `3306` | MariaDB port |
| `DB_NAME` | `forum` | Database name — must stay `forum` |
| `DB_USER` | `forum` | Database user |
| `DB_PASSWORD` | `forum_password` | Database password |
| `JWT_SECRET` | *(random)* | Signs access tokens and email confirmation links |
| `JWT_ALGORITHM` | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `120` | Token lifetime |
| `BCRYPT_ROUNDS` | `12` | Hashing cost (lower in tests) |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins |
| `APP_BASE_URL` | `http://127.0.0.1:8000` | Start of the links sent by email |

`.env` is git-ignored. Variables already exported in the shell take precedence
over the file.

### 3. Create the database and its user

Open a MariaDB shell as an administrator — `sudo mariadb` on Linux, or
`mariadb -u root -p` on Windows and macOS — and run:

```sql
CREATE DATABASE IF NOT EXISTS forum
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'forum'@'127.0.0.1' IDENTIFIED BY 'forum_password';
CREATE USER IF NOT EXISTS 'forum'@'localhost' IDENTIFIED BY 'forum_password';

GRANT ALL PRIVILEGES ON forum.* TO 'forum'@'127.0.0.1';
GRANT ALL PRIVILEGES ON forum.* TO 'forum'@'localhost';
FLUSH PRIVILEGES;
```

### 4. Load the schema and seed data

From the repository root:

```bash
set -a
source .env
set +a

mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p \
  < database/schema.sql

mariadb --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p "$DB_NAME" \
  < database/seed.sql
```

On Windows (PowerShell has no `<` redirection, so pipe the files in):

```powershell
Get-Content database/schema.sql -Raw | mariadb -u forum -p
Get-Content database/seed.sql -Raw | mariadb -u forum -p forum
```

If the MariaDB service is not running, start it from an administrator
PowerShell with `Start-Service MariaDB`.

The seed creates 6 users, 8 topics and 16 replies. Every seed account uses the
password `password123`; `ana_admin` is the admin account. These are development
credentials — never use them in a deployed environment.

> Upgrading an existing database? Apply the migrations in order, once each
> (they are safe to re-run): `database/migrations/001_add_topic_anonymity.sql`
> adds anonymous topics, and `002_add_email_confirmed.sql` adds email
> confirmation and marks existing users as confirmed.
> See [database/README.md](database/README.md) for the full setup guide,
> verification queries and troubleshooting.

### 5. Install dependencies and run the app

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r backend/requirements.txt

uvicorn backend.main:app --reload
```

On Windows use `python` instead of `python3`. If PowerShell refuses to run the
activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

Open **<http://127.0.0.1:8000>** for the frontend and
**<http://127.0.0.1:8000/docs>** for the interactive Swagger UI.

Check the wiring with:

```bash
curl http://127.0.0.1:8000/health
# {"status":"ok","database":"ok"}
```

In Swagger, call `POST /api/auth/login`, copy `access_token`, click
**Authorize** and paste it to try the authenticated endpoints. Restart Uvicorn
after changing `.env` — configuration is read once at import time.

## Testing

The tests replace the database with in-memory fakes (pytest `monkeypatch`), so
they run without MariaDB — only step 5's dependencies are needed:

```bash
python -m pytest -q backend/tests
```

Coverage for the service (business) layer:

```bash
python -m pytest -q --cov=backend/services --cov-report=term-missing backend/tests
```

The brief requires at least 80% unit-test coverage of the service layer; CI
enforces it with `--cov-fail-under=80` and fails the build below that. The
current suite has 267 tests and the services are at about 95%.

CI (`.github/workflows/ci.yml`) runs on every push and pull request to `main`:
it starts a MariaDB 11 service, loads `schema.sql` and `seed.sql`, runs the
tests with the coverage gate, and smoke-tests the running app.

## API Overview

All application routes are mounted under `/api`; `/`, `/static`, `/health`,
`/docs` and `/redoc` are served at the root.

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | API and database health |
| `GET` | `/api/stats` | Public totals: users, topics, replies |
| `POST` | `/api/auth/register` | Create an account |
| `GET` | `/api/auth/confirm-email?token=` | Confirm an email (the link from the confirmation email) |
| `POST` | `/api/auth/login` | Log in, receive a Bearer token (email must be confirmed) |
| `GET` | `/api/users?q=` | Search members (public fields) |
| `GET` | `/api/users/me` | Current profile |
| `PATCH` | `/api/users/me` | Update current profile |
| `PUT` | `/api/users/me/password` | Change password |
| `DELETE` | `/api/users/me` | Delete own account |
| `GET` | `/api/users/me/topics` | Topics you created (including your private ones) |
| `GET` | `/api/users/me/replies` | Replies you wrote |
| `GET` | `/api/users/top-voted` | Top 10 members by like/dislike ratio (public) |
| `GET` | `/api/users/{user_id}/replies` | A member's replies, only in topics you can see; `?page=`, `?page_size=` |
| `GET` | `/api/users/{user_id}` | Profile by ID (self or admin) |
| `GET` | `/api/topic` | Visible topics; accepts `?q=`, `?sort=newest\|replies`, `?tag=`, `?page=`, `?page_size=` |
| `GET` | `/api/topic/top` | Ten most-replied-to and ten newest visible topics |
| `POST` | `/api/topic/create` | Create a topic |
| `GET` | `/api/topic/{topic_id}` | Topic details |
| `PATCH` | `/api/topic/edit/{topic_id}` | Edit a topic, or set/clear its best reply (author or admin) |
| `PATCH` | `/api/topic/{topic_id}/lock` | Lock or unlock a topic (admin) |
| `DELETE` | `/api/topic/delete/{topic_id}` | Delete a topic (author or admin) |
| `GET` | `/api/topic/invitations` | Your pending invitations |
| `GET` | `/api/topic/{topic_id}/members` | Members of a private topic |
| `POST` | `/api/topic/{topic_id}/invitations` | Invite a member (author or admin) |
| `POST` | `/api/topic/{topic_id}/invitations/accept` | Accept an invitation |
| `POST` | `/api/topic/{topic_id}/invitations/reject` | Reject an invitation |
| `DELETE` | `/api/topic/{topic_id}/invitations/{user_id}` | Withdraw a pending invitation |
| `DELETE` | `/api/topic/{topic_id}/members/{user_id}` | Remove an accepted member (author or admin) |
| `DELETE` | `/api/topic/{topic_id}/members/me` | Leave a private topic you joined |
| `GET` | `/api/topics/{topic_id}/replies` | List a topic's replies; `?page=`, `?page_size=` (max 100) |
| `POST` | `/api/topics/{topic_id}/replies` | Post a reply |
| `GET` | `/api/replies/{reply_id}` | Read a reply |
| `PUT` | `/api/replies/{reply_id}` | Edit your reply |
| `DELETE` | `/api/replies/{reply_id}` | Delete your reply (or admin) |
| `PUT` | `/api/replies/{reply_id}/vote` | Upvote/downvote a reply |
| `DELETE` | `/api/replies/{reply_id}/vote` | Remove your vote |
| `PUT` | `/api/topics/{topic_id}/best-reply` | Choose the best reply (topic author) |
| `DELETE` | `/api/topics/{topic_id}/best-reply` | Clear the best reply (topic author) |
| `GET` | `/api/tags` | Approved tags |
| `POST` | `/api/tags/requests` | Request a new tag (needs admin approval) |
| `GET` | `/api/topics/tagged?tag=` | Topics that have all the given tags (repeat `tag=`) |
| `GET` | `/api/topics/{topic_id}/tags` | Tags on one topic |
| `PUT` | `/api/topics/{topic_id}/tags` | Replace a topic's tags (author or admin) |
| `GET` | `/api/admin/users` | Search all users (admin) |
| `GET` | `/api/admin/users/{user_id}` | Full profile (admin) |
| `PATCH` | `/api/admin/users/{user_id}/role` | Promote/demote (admin) |
| `POST` | `/api/admin/users/{user_id}/block` · `/unblock` | Block or unblock (admin) |
| `DELETE` | `/api/admin/users/{user_id}` | Delete a user (admin) |
| `GET` | `/api/admin/tags?status=` | All tags, filterable by status (admin) |
| `POST` | `/api/admin/tags` | Create an approved tag (admin) |
| `PATCH` | `/api/admin/tags/{tag_id}` | Approve or rename a tag (admin) |
| `DELETE` | `/api/admin/tags/{tag_id}` | Delete a tag or reject a request (admin) |

## Showcase

The interface is a single responsive page: the discussion feed with search,
sorting, tag filters and paging, the open discussion with its replies, and
sections for invitations, member replies and the top members. Login,
registration, your account and the admin panel (members and tags) open as
focused standalone views (`#login`, `#register`, `#account`, `#admin`). Request
outcomes are shown inline and through an optional API debug drawer.

#### Home Page — before and after login

Signed out, the feed is read-only and the header offers **Log in** / **Register**:

![Home page while signed out](docs/screenshots/home-signed-out.png)

Signed in, you can create discussions, reply, vote, edit or delete your own
content, and manage your account:

![Home page while signed in](docs/screenshots/home-signed-in.png)

#### Login Page

The login/registration card also opens as a focused standalone view (for
example via the `#login` fragment):

![Login page](docs/screenshots/login.png)

## Database Diagram

MariaDB schema in third normal form: users author topics and replies, replies
carry votes, private topics have membership rows, and tags attach to topics
through a junction table.

```mermaid
erDiagram
    users ||--o{ topics : "authors"
    users ||--o{ replies : "writes"
    users ||--o{ reply_votes : "casts"
    users ||--o{ topic_members : "joins"
    users ||--o{ tags : "requests"
    topics ||--o{ replies : "contains"
    topics ||--o{ topic_members : "has"
    topics ||--o{ topic_tags : "tagged with"
    topics }o--o| replies : "best reply"
    replies ||--o{ reply_votes : "receives"
    tags ||--o{ topic_tags : "labels"

    users {
        INT id PK
        VARCHAR first_name
        VARCHAR last_name
        VARCHAR email UK
        VARCHAR username UK
        VARCHAR password_hash
        VARCHAR role "user | admin"
        BOOLEAN is_blocked
        BOOLEAN email_confirmed
        VARCHAR profile_picture
        DATETIME created_at
    }

    topics {
        INT id PK
        INT author_id FK
        VARCHAR title
        TEXT content
        BOOLEAN is_locked
        BOOLEAN is_private
        BOOLEAN is_anonymous
        INT best_reply_id FK
        DATETIME created_at
    }

    replies {
        INT id PK
        INT topic_id FK
        INT author_id FK
        TEXT content
        DATETIME created_at
    }

    reply_votes {
        INT user_id PK, FK
        INT reply_id PK, FK
        TINYINT value "1 | -1"
    }

    topic_members {
        INT topic_id PK, FK
        INT user_id PK, FK
        VARCHAR status "invited | accepted"
    }

    tags {
        INT id PK
        VARCHAR name UK
        VARCHAR status "pending | approved"
        INT requested_by FK
    }

    topic_tags {
        INT topic_id PK, FK
        INT tag_id PK, FK
    }
```

Foreign keys cascade on delete (votes, replies and memberships disappear with
their parent), `CHECK` constraints keep `role`, vote values, membership and tag
statuses inside their allowed sets, and `topics.best_reply_id` is added after
`replies` because the two tables reference each other.

## Project Structure

```
forum/
├── backend/
│   ├── main.py              # FastAPI app, router registration, /health
│   ├── core/                # config, JWT + bcrypt, auth dependencies, errors
│   ├── db/database.py       # raw-SQL MariaDB layer (connect, read, write)
│   ├── models/              # Pydantic request/response schemas
│   ├── routers/             # HTTP endpoints
│   ├── services/            # business logic, framework-agnostic
│   ├── tests/               # pytest suite
│   └── requirements.txt
├── frontend/
│   ├── templates/           # Jinja2 page shell
│   └── static/              # app.js, app.css, favicon
├── database/
│   ├── schema.sql           # tables, constraints, indexes
│   ├── seed.sql             # development data
│   ├── migrations/          # incremental schema changes
│   └── README.md            # detailed MariaDB setup guide
├── docs/screenshots/        # README images
├── .github/workflows/ci.yml # compile, schema load, tests, smoke test
└── .env.example
```

The backend is layered **router → service → database**. Routers translate HTTP
and declare response models, services hold the business rules and raise domain
errors, and `db/database.py` is the only place that speaks SQL. Services never
import FastAPI, which keeps them unit-testable.

## Roadmap

Possible next steps:

- **Real email delivery** — confirmation emails are written to the server log
  for now; send them through an SMTP provider instead.
- **Profile pictures** — the `users.profile_picture` column exists but nothing
  uploads to it yet.
- **Members' topics** — list another member's topics, as already done for
  replies.
- **Hosting** — deploy the app to a public provider.

## Contributors

For further information, please feel free to contact us:

| Authors | Emails | GitHub |
| --- | --- | --- |
| Nikola Simov | nsimov06@gmail.com | [@nikolasimov](https://github.com/nikolasimov) |
| Tinko Stratiev | tinkostratiev@gmail.com | [@Steve99bs](https://github.com/Steve99bs) |
| Yavor Bratanov | bratanov2005@gmail.com | [@yavor05](https://github.com/yavor05) |

Contributions are welcome: fork the repository, work on a feature branch and
open a pull request against `main`. The CI workflow runs on every pull request
and must pass before merging.
