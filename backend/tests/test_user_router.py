import pytest

from backend.core.dependencies import CurrentUser
from backend.core.exceptions import AuthorizationError
from backend.routers import user_router


def test_get_user_returns_own_profile(monkeypatch):
    profile = {"id": 7}
    monkeypatch.setattr(user_router.user_service, "get_user_by_id", lambda user_id: profile)

    result = user_router.get_user(7, CurrentUser(7, "user", "user", False))

    assert result is profile


def test_get_user_rejects_another_user_for_non_admin(monkeypatch):
    def unexpected_lookup(_user_id):
        pytest.fail("profile lookup must not run for an unauthorized user")

    monkeypatch.setattr(user_router.user_service, "get_user_by_id", unexpected_lookup)

    with pytest.raises(AuthorizationError) as error:
        user_router.get_user(8, CurrentUser(7, "user", "user", False))

    assert error.value.code == "admin_required"


def test_admin_can_get_another_users_profile(monkeypatch):
    profile = {"id": 8}
    monkeypatch.setattr(user_router.user_service, "get_user_by_id", lambda user_id: profile)

    result = user_router.get_user(8, CurrentUser(7, "admin", "admin", False))

    assert result is profile
