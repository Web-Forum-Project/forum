"""Application settings, read once at import time from the environment.

Loading order (first match wins):
  1. Variables exported in the shell.
  2. `<repo>/.env`, if present.
  3. The defaults declared in this module.

Values are read when the module is imported, so changing `.env` requires
restarting the process.
"""
import os
import secrets
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
except ModuleNotFoundError: 
    def load_dotenv(*_args, **_kwargs) -> bool:
        return False

# backend/core/config.py -> backend/core -> backend -> <repo root>
REPO_ROOT = Path(__file__).resolve().parents[2]

# `override=False` (the default) is what makes rule 1 above hold: variables
# already in the environment are never replaced by .env values.
load_dotenv(REPO_ROOT / ".env", override=False)


def _get_str(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _get_int(name: str, default: int) -> int:
    """Parse an int setting, failing at startup instead of at request time."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from None


def _get_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


JWT_SECRET = _get_str("JWT_SECRET", "")
JWT_ALGORITHM = _get_str("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = _get_int("ACCESS_TOKEN_EXPIRE_MINUTES", 120)
BCRYPT_ROUNDS = _get_int("BCRYPT_ROUNDS", 12)
CORS_ORIGINS = _get_list("CORS_ORIGINS", ["*"])
# Start of the links the app sends by email (e.g. the confirmation link).
# Change it when the app runs anywhere other than this machine.
APP_BASE_URL = _get_str("APP_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

# True when no JWT_SECRET was configured: a random per-process secret is used
# so tokens are never signed with a publicly known key. The downside is that
# every restart invalidates existing tokens.
USING_DEFAULT_JWT_SECRET = not JWT_SECRET
if USING_DEFAULT_JWT_SECRET:
    JWT_SECRET = secrets.token_hex(32)
    print(
        "WARNING: JWT_SECRET is not set; generated a random development secret. "
        "Existing tokens will be invalidated on restart. "
        "Set JWT_SECRET in .env for a stable value.",
        file=sys.stderr,
    )

