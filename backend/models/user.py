"""Request and response schemas for users and authentication.

Request models are intentionally restrictive: ``extra="forbid"`` rejects any
field that was not explicitly declared, so a client cannot inject ``role`` or
``is_blocked`` during registration.

Response models never declare ``password_hash``. Because Pydantic drops keys it
does not know about, a password hash cannot leak even if a query selects it.
"""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Role = Literal["user", "admin"]

# bcrypt refuses inputs longer than 72 bytes; the limit is in UTF-8 bytes, not
# characters, so a Cyrillic password of 37 characters already fails.
MAX_PASSWORD_BYTES = 72
MIN_PASSWORD_BYTES = 8


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _validate_password_bytes(value: str) -> str:
    """Passwords are never trimmed; only their encoded length is limited."""
    encoded_length = len(value.encode("utf-8"))
    if encoded_length > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes when UTF-8 encoded")
    if encoded_length < MIN_PASSWORD_BYTES:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_BYTES} bytes when UTF-8 encoded")
    return value


def _validate_name(value: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ValueError("Must not be blank")
    return trimmed


class RegisterRequest(StrictModel):
    first_name: Annotated[str, Field(min_length=2, max_length=32)]
    last_name: Annotated[str, Field(min_length=2, max_length=32)]
    email: Annotated[EmailStr, Field(max_length=255)]
    username: Annotated[str, Field(min_length=2, max_length=16)]
    password: Annotated[str, Field(min_length=MIN_PASSWORD_BYTES, max_length=MAX_PASSWORD_BYTES)]

    _trim_names = field_validator("first_name", "last_name")(_validate_name)
    _trim_username = field_validator("username")(_validate_name)
    _lower_email = field_validator("email")(lambda value: value.strip().lower())
    _password_bytes = field_validator("password")(_validate_password_bytes)


class LoginRequest(StrictModel):
    identifier: Annotated[str, Field(min_length=1, max_length=255)]
    password: Annotated[str, Field(min_length=1, max_length=1024)]

    @field_validator("identifier")
    @classmethod
    def _trim_identifier(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Must not be blank")
        return trimmed


class UserUpdateRequest(StrictModel):
    first_name: Annotated[str, Field(min_length=2, max_length=32)] | None = None
    last_name: Annotated[str, Field(min_length=2, max_length=32)] | None = None
    email: Annotated[EmailStr, Field(max_length=255)] | None = None

    _trim_names = field_validator("first_name", "last_name")(_validate_name)
    _lower_email = field_validator("email")(lambda value: value.strip().lower())

    def changes(self) -> dict[str, str]:
        """Only the fields the client actually sent a value for."""
        return {name: value for name, value in self.model_dump().items() if value is not None}


class PasswordChangeRequest(StrictModel):
    current_password: Annotated[str, Field(min_length=1, max_length=1024)]
    new_password: Annotated[str, Field(min_length=MIN_PASSWORD_BYTES, max_length=MAX_PASSWORD_BYTES)]

    _new_password_bytes = field_validator("new_password")(_validate_password_bytes)


class RoleUpdateRequest(StrictModel):
    role: Role


class UserResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: str
    username: str
    role: str
    is_blocked: bool
    email_confirmed: bool = False
    profile_picture: str | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserResponse


class UserListResponse(BaseModel):
    items: list[UserResponse]
    total: int
    page: int
    page_size: int


class MemberResponse(BaseModel):
    """Public member fields for non-admin lookups.

    Deliberately narrow: ``email``, ``role`` and ``is_blocked`` are admin-only
    data, and Pydantic drops them even if a query selects them.
    """

    id: int
    username: str
    first_name: str
    last_name: str


class MemberListResponse(BaseModel):
    items: list[MemberResponse]
    total: int
    page: int
    page_size: int
