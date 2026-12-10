"""Authenticated user profile endpoints."""
from fastapi import APIRouter, Depends, Query, Response, status

from backend.core.dependencies import CurrentUser, get_current_user, require_admin
from backend.models.user import (
    MemberListResponse,
    PasswordChangeRequest,
    UserResponse,
    UserUpdateRequest,
)
from backend.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "",
    response_model=MemberListResponse,
    summary="Search members by name, username or ID (public fields only)",
)
def search_members(
    q: str = Query(..., min_length=1, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=25),
    _current: CurrentUser = Depends(get_current_user),
):
    return user_service.search_members(q, page=page, page_size=page_size)


@router.get("/me", response_model=UserResponse, summary="Get the current user's profile")
def get_me(current: CurrentUser = Depends(get_current_user)):
    return user_service.get_user_by_id(current.id)


@router.patch("/me", response_model=UserResponse, summary="Update the current user's profile")
def update_me(
    payload: UserUpdateRequest,
    current: CurrentUser = Depends(get_current_user),
):
    return user_service.update_profile(current.id, payload)


@router.put(
    "/me/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the current user's password",
)
def change_password(
    payload: PasswordChangeRequest,
    current: CurrentUser = Depends(get_current_user),
):
    user_service.change_password(
        current.id,
        payload.current_password,
        payload.new_password,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete the current user's account",
)
def delete_me(current: CurrentUser = Depends(get_current_user)):
    user_service.delete_self(current.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{user_id}", response_model=UserResponse, summary="Get a user's profile by ID")
def get_user(user_id: int, current: CurrentUser = Depends(get_current_user)):
    if user_id != current.id:
        require_admin(current)
    return user_service.get_user_by_id(user_id)
