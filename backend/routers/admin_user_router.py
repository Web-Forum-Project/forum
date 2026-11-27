"""Admin-only user search and management endpoints."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from backend.core.dependencies import CurrentUser, require_admin
from backend.models.user import Role, RoleUpdateRequest, UserListResponse, UserResponse
from backend.services import user_service

router = APIRouter(prefix="/admin/users", tags=["admin users"])


@router.get("", response_model=UserListResponse, summary="Search and list users")
def search_users(
    q: Annotated[str | None, Query(max_length=255)] = None,
    role: Role | None = None,
    is_blocked: bool | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    _: CurrentUser = Depends(require_admin),
):
    return user_service.search_users(q, role, is_blocked, page, page_size)


@router.get("/{user_id}", response_model=UserResponse, summary="Get a user's full profile")
def get_user(user_id: int, _: CurrentUser = Depends(require_admin)):
    return user_service.get_user_by_id(user_id)


@router.patch("/{user_id}/role", response_model=UserResponse, summary="Change a user's role")
def update_role(
    user_id: int,
    payload: RoleUpdateRequest,
    current: CurrentUser = Depends(require_admin),
):
    return user_service.set_role(user_id, current.id, payload.role)


@router.post("/{user_id}/block", response_model=UserResponse, summary="Block a user")
def block_user(user_id: int, current: CurrentUser = Depends(require_admin)):
    return user_service.set_blocked(user_id, current.id, True)


@router.post("/{user_id}/unblock", response_model=UserResponse, summary="Unblock a user")
def unblock_user(user_id: int, current: CurrentUser = Depends(require_admin)):
    return user_service.set_blocked(user_id, current.id, False)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a user",
)
def delete_user(
    user_id: int,
    current: CurrentUser = Depends(require_admin),
):
    user_service.admin_delete_user(user_id, current.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
