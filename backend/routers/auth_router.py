"""Authentication endpoints: registration and login."""
from fastapi import APIRouter, status

from backend.core import config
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
