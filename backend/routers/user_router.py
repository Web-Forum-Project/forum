"""User profile endpoints. Public and admin routes will be added here."""
from fastapi import APIRouter, Depends

from backend.core.dependencies import CurrentUser, get_current_user
from backend.models.user import UserResponse
from backend.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse, summary="Get the current user's profile")
def get_me(current: CurrentUser = Depends(get_current_user)):
    return user_service.get_self(current.id)
