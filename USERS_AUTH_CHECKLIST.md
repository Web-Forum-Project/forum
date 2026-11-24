# Users & Authentication — Implementation Checklist

Owner: Nikola · Scope: backend users, auth, roles, profiles, user search, blocking, admin user management.
Stack: FastAPI + uvicorn, MariaDB, raw SQL (no ORM), Bearer JWT, Pydantic v2.

Legend: `[x]` done · `[ ]` todo · `P1`–`P6` = plan phase.

---

## P0 — Skeleton (DONE)

- [x] FastAPI app starts; `GET /health` returns 200/503 based on MariaDB
- [x] Raw-SQL data layer, MariaDB only, `?` placeholders (`backend/db/database.py`)
- [x] SQLite artifacts removed (`forum.db`, `init_db.py`, `schema_sqlite.sql`)
- [x] MariaDB config via `.env` (`.env.example` committed, `.env` ignored)
- [x] Package `__init__.py` files; `python-dotenv` + `mariadb` + `httpx` in requirements
- [x] `database/README.md` with setup + troubleshooting
- [ ] Local sanity: `forum` DB created, schema + seed loaded (6 users, 8 topics, 16 replies)
- [ ] Baseline committed on `main` (a9613d3 and earlier)

---

## P1 — Foundation (models, config, security, exceptions)

### Files to create
- [ ] `backend/core/__init__.py`
- [ ] `backend/core/config.py`
- [ ] `backend/core/security.py`
- [ ] `backend/core/exceptions.py`
- [ ] `backend/core/dependencies.py`
- [ ] `pytest.ini`

### `config.py`
- [ ] Load `.env` from repo root; shell env wins
- [ ] `JWT_SECRET` (dev default + warning if default used), `JWT_ALGORITHM=HS256`, `ACCESS_TOKEN_EXPIRE_MINUTES=120`
- [ ] `BCRYPT_ROUNDS` (default 12, tests use 4)
- [ ] `CORS_ORIGINS`, `API_PREFIX=/api`

### `security.py`
- [ ] `hash_password` / `verify_password` (bcrypt, UTF-8 bytes, 72-byte guard)
- [ ] `create_access_token(user_id)` → `{sub, iat, exp, type:"access"}`
- [ ] `decode_access_token(token)` → raises `AuthenticationError` on invalid/expired/tampered
- [ ] Catch bcrypt/PyJWT internals, never leak as 500

### `exceptions.py`
- [ ] `AppError` base + `BadRequestError`(400), `AuthenticationError`(401), `AuthorizationError`(403), `NotFoundError`(404), `ConflictError`(409)
- [ ] `register_exception_handlers(app)` → `{"detail", "code"}` for `AppError`
- [ ] `RequestValidationError` → 422 keeping FastAPI's `detail` list + `code: "validation_error"`
- [ ] 401 responses include `WWW-Authenticate: Bearer`

### `dependencies.py`
- [ ] `CurrentUser` (id, username, role, is_blocked)
- [ ] `HTTPBearer(auto_error=False)` → missing/invalid → 401
- [ ] `get_optional_user` → `CurrentUser | None`
- [ ] `get_current_user` → loads user from DB per request; deleted user → 401
- [ ] `require_admin` → role admin AND not blocked, else 403
- [ ] `require_active_user` → blocks blocked users with 403 (for teammates' write routes)

**Acceptance:** tests for hash/verify + token encode/decode/expiry/tamper pass; 401 carries `WWW-Authenticate`.

---

## P2 — Pydantic models (`backend/models/user.py`)

Request models (`extra="forbid"`):
- [ ] `RegisterRequest`: first_name/last_name 2–32 trimmed, email valid+n ≤255 (lowercased), username 2–16 trimmed, password 8–72 UTF-8 bytes (never trimmed)
- [ ] `LoginRequest`: `identifier` 1–255 (username or email), `password` 1–1024
- [ ] `UserUpdateRequest`: optional first_name/last_name/email only (no username/role/is_blocked)
- [ ] `PasswordChangeRequest`: current_password + new_password (same rules)
- [ ] `RoleUpdateRequest`: Literal["user","admin"]
- [ ] Reject `role`/`is_blocked` on register with 422

Response models (never expose `password_hash`):
- [ ] `UserResponse`: id, first_name, last_name, email, username, role, is_blocked, profile_picture, created_at
- [ ] `UserPublicResponse`: id, username, role, profile_picture, created_at (no email, no real names)
- [ ] `TokenResponse`: access_token, token_type="bearer", expires_in, user
- [ ] `UserListResponse`: items, total, page, page_size

**Acceptance:** every boundary (2/32, 16, 8/72 bytes) covered by tests.

---

## P3 — User service (`backend/services/user_service.py`)

No FastAPI imports; takes Pydantic models, returns sanitized dicts, raises domain exceptions.

- [ ] `register_user` — normalize, uniqueness check, hash, insert; DB integrity error → 409
- [ ] `authenticate` — lookup by `LOWER(email)` OR `LOWER(username)`; generic 401 on any failure (no enumeration)
- [ ] `get_self` / `get_public` / `get_auth_row` — explicit column lists, no `SELECT *`
- [ ] `update_profile` — partial; email uniqueness excluding self (409); empty update → 400; null fields ignored
- [ ] `change_password` — wrong current → 400; update hash
- [ ] `delete_self` — sole active admin → 409; hard delete (cascade)
- [ ] `search_users(q, role, is_blocked, page, page_size)` — `INSTR(LOWER(col), LOWER(?))` on username/email/first/last; count + page
- [ ] `set_role` — existence, self-action 409, idempotent
- [ ] `set_blocked` — existence, self-action 409, idempotent
- [ ] `admin_delete_user` — existence, self-action 409

**Acceptance:** ≥85% `user_service.py` coverage.

---

## P4 — Routers + app wiring

### `backend/routers/auth_router.py` (new)
- [ ] `POST /api/auth/register` → 201 `UserResponse`
- [ ] `POST /api/auth/login` → 200 `TokenResponse`

### `backend/routers/user_router.py`
- [ ] `GET /api/users/me`, `PATCH /api/users/me` (declared BEFORE `/{user_id}`)
- [ ] `PUT /api/users/me/password` → 204
- [ ] `DELETE /api/users/me` → 204
- [ ] `GET /api/users/{user_id}` (public, `UserPublicResponse`)
- [ ] `admin_router` → `/api/admin/users` search + detail

### `backend/main.py`
- [ ] `create_app()`: title/description/tags, CORS, exception handlers
- [ ] Include auth + user routers under `API_PREFIX`; admin router under `/api/admin`
- [ ] Keep `/health`; `app = create_app()`

**Acceptance:** register → login → me → patch → password change → delete works in `TestClient`.

---

## P5 — Admin endpoints

- [ ] `GET /api/admin/users?q=&role=&is_blocked=&page=&page_size=`
- [ ] `GET /api/admin/users/{id}`
- [ ] `PATCH /api/admin/users/{id}/role`
- [ ] `POST /api/admin/users/{id}/block` · `POST .../unblock`
- [ ] `DELETE /api/admin/users/{id}`
- [ ] Guards: no self-role-change / self-block / self-delete (409); non-admin 403; blocked admin 403
- [ ] Privacy: public profile hides email/names; self & admin see them

---

## P6 — Tests (`backend/tests/`)

- [ ] `pytest.ini`: `testpaths = backend/tests`, `pythonpath = .`
- [ ] `conftest.py`: env set BEFORE app import (`JWT_SECRET`, `BCRYPT_ROUNDS=4`); temp MariaDB test DB; minimal seed (admin, user, blocked user)
- [ ] Replace empty `backend/tests/test.py` with `test_auth.py`, `test_profile.py`, `test_admin.py`, `test_dependencies.py`
- [ ] Registration: valid, duplicate email/username (case-insensitive), length/email/password rules, role injection 422
- [ ] Login: username/email, case-insensitive, wrong password 401, blocked user can log in
- [ ] JWT: missing/invalid/expired/tampered/deleted-user → 401
- [ ] Profile: partial update, duplicate email 409, empty PATCH 400, immutable username 422
- [ ] Password: wrong current 400, new works, old fails
- [ ] Deletion: self-delete 204, cascade, sole-active-admin 409
- [ ] Admin search: all four fields, filters, pagination, literal `%`/`_`
- [ ] Admin roles/block/delete: promote/demote, idempotent, self 409, 404, non-admin 403
- [ ] Coverage gate: `pytest --cov=backend.services --cov=backend.core --cov-fail-under=80`

---

## P7 — MariaDB verification

- [ ] Init DB with your credentials (root is fine locally)
- [ ] Run the app against MariaDB; full smoke flow (register, login, me, search, block, delete)
- [ ] Verify rows directly in MariaDB; check unicode names + case-insensitive email/username

---

## P8 — Docs & git

- [ ] Root `README.md`: project description (programming-learning forum), GitHub link, setup, run, test commands, auth examples, seed accounts, ER diagram
- [ ] ER diagram image (Mermaid + exported PNG) for the "database relations image" requirement
- [ ] Confirm `.env`, `*.db` not tracked
- [ ] Work on `feat/users-auth` branch, granular commits, PR to `main`

---

## Cross-team handoff

- [ ] Tell team: `/api` prefix, admin under `/api/admin/*`, `AppError`→JSON `{detail, code}`
- [ ] Teammates apply `Depends(require_active_user)` to topic/reply create/edit/delete + votes
- [ ] Final check: block a user → `POST /api/topics` and reply creation return 403
- [ ] Agree who owns: top-10 users, public stats, private-topic visibility, tag flows

---

## Definition of done

- [ ] `uvicorn backend.main:app` starts; `/docs`, `/openapi.json` work
- [ ] Full register→login→profile→password→delete flow works
- [ ] All validation rules enforced; 409 on duplicates; bcrypt hashes never returned
- [ ] 401/403 matrices correct (tokens, roles, blocked users, blocked admins)
- [ ] Admin search + role/block/delete with guards working
- [ ] Service coverage ≥80% (target 85%); suite green
- [ ] MariaDB smoke verified
- [ ] Docs + ER diagram done; no secrets in git
