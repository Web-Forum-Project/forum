"""Authentication endpoints: registration, email confirmation and login."""
from fastapi import APIRouter, Query, status
from fastapi.responses import RedirectResponse

from backend.core import config
from backend.core.exceptions import AppError
from backend.core.security import create_access_token
from backend.models.user import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from backend.services import user_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
)
def register(payload: RegisterRequest):
    return user_service.register_user(payload)


@router.get(
    "/confirm-email",
    response_class=RedirectResponse,
    summary="Confirm your email with the link from the confirmation email",
)
def confirm_email(token: str = Query(..., min_length=1)):
    # A link in an email is always opened with GET, so this route is a GET.
    # After confirming, send the person to the login page instead of raw JSON.
    try:
        user_service.confirm_email(token)
    except AppError:
        # Invalid, expired, or for a deleted account: the page explains it.
        return RedirectResponse("/?email_confirmed=0#login")
    return RedirectResponse("/?email_confirmed=1#login")


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in and receive a Bearer access token",
)
def login(payload: LoginRequest):
    user = user_service.authenticate(payload.identifier, payload.password)
    return TokenResponse(
        access_token=create_access_token(user["id"]),
        expires_in=config.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user,
    )
