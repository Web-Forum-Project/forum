"""Authenticated user profile endpoints."""
from fastapi import APIRouter, Depends, Query, Response, status

from backend.core.dependencies import ROLE_ADMIN, CurrentUser, get_current_user, require_admin
from backend.models.reply import Reply, ReplyListResponse, TopVotedUser
from backend.models.topic import Topic
from backend.models.user import (
    MemberListResponse,
    PasswordChangeRequest,
    UserResponse,
    UserUpdateRequest,
)
from backend.services import reply_service, topic_service, user_service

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


@router.get(
    "/top-voted",
    response_model=list[TopVotedUser],
    summary="Top 10 users by like/dislike ratio on their replies",
)
def top_voted_users():
    return reply_service.top_users_by_vote_ratio()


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


@router.get(
    "/me/topics",
    response_model=list[Topic],
    summary="List the topics you created, including your private ones",
)
def my_topics(current: CurrentUser = Depends(get_current_user)):
    # Self-only view: get_topics_by_author() keeps anonymous authors visible,
    # so it must never be reused to render somebody else's profile.
    return topic_service.get_topics_by_author(current.id)


@router.get(
    "/me/replies",
    response_model=list[Reply],
    summary="List the replies you wrote",
)
def my_replies(current: CurrentUser = Depends(get_current_user)):
    return reply_service.get_by_author(current.id)


@router.get(
    "/{user_id}/replies",
    response_model=ReplyListResponse,
    summary="List another user's replies (only those in topics you can open)",
)
def list_user_replies(
    user_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=reply_service.DEFAULT_PAGE_SIZE, ge=1, le=reply_service.MAX_PAGE_SIZE),
    current: CurrentUser = Depends(get_current_user),
):
    user_service.get_user_by_id(user_id)  # 404 for a missing user
    return reply_service.get_visible_by_author(
        user_id,
        viewer_id=current.id,
        viewer_is_admin=current.role == ROLE_ADMIN,
        page=page,
        page_size=page_size,
    )


@router.get("/{user_id}", response_model=UserResponse, summary="Get a user's profile by ID")
def get_user(user_id: int, current: CurrentUser = Depends(get_current_user)):
    if user_id != current.id:
        require_admin(current)
    return user_service.get_user_by_id(user_id)
