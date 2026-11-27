"""User profile endpoints. Public and admin routes will be added here."""
from fastapi import APIRouter, Depends

from backend.core.dependencies import CurrentUser, get_current_user, require_admin
from backend.models.user import UserResponse
from backend.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse, summary="Get the current user's profile")
def get_me(current: CurrentUser = Depends(get_current_user)):
    return user_service.get_self(current.id)


@router.get("/{user_id}", response_model=UserResponse, summary="Get a user's profile by ID")
def get_user(user_id: int, current: CurrentUser = Depends(get_current_user)):
    if user_id != current.id:
        require_admin(current)
    return user_service.get_user_by_id(user_id)
