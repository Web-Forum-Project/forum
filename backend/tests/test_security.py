"""Login and email-confirmation tokens (backend/core/security.py)."""
import datetime as dt

import jwt
import pytest

from backend.core import config, security
from backend.core.exceptions import AuthenticationError


@pytest.mark.parametrize(
    ("create", "decode"),
    [
        (security.create_access_token, security.decode_access_token),
        (security.create_email_token, security.decode_email_token),
    ],
)
def test_token_round_trips_to_the_user_id(create, decode):
    assert decode(create(7)) == 7


@pytest.mark.parametrize(
    ("create", "decode"),
    [
        # A confirmation link must not work as a login token...
        (security.create_email_token, security.decode_access_token),
        # ...and a login token must not confirm an email.
        (security.create_access_token, security.decode_email_token),
    ],
)
def test_token_types_cannot_be_swapped(create, decode):
    with pytest.raises(AuthenticationError) as error:
        decode(create(7))
    assert error.value.code == "invalid_token"


def _signed(payload, secret=None):
    return jwt.encode(payload, secret or config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


_PAST = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)
_FUTURE = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)


@pytest.mark.parametrize(
    ("token", "code"),
    [
        ("", "not_authenticated"),
        ("not-a-jwt", "invalid_token"),
        (_signed({"sub": "7", "exp": _PAST, "type": "email_confirm"}), "token_expired"),
        (_signed({"sub": "7", "exp": _FUTURE, "type": "email_confirm"}, secret="x" * 32), "invalid_token"),
        (_signed({"sub": "abc", "exp": _FUTURE, "type": "email_confirm"}), "invalid_token"),
        (_signed({"sub": "7", "exp": _FUTURE}), "invalid_token"),
    ],
    ids=["empty", "garbage", "expired", "wrong-secret", "bad-user-id", "no-type"],
)
def test_bad_email_tokens_are_rejected(token, code):
    with pytest.raises(AuthenticationError) as error:
        security.decode_email_token(token)
    assert error.value.code == code


def test_email_token_lasts_24_hours():
    payload = jwt.decode(
        security.create_email_token(7), config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM]
    )
    assert payload["exp"] - payload["iat"] == security.EMAIL_TOKEN_EXPIRE_HOURS * 3600
