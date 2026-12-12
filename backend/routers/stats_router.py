"""Public statistics shown to signed-out visitors."""
from fastapi import APIRouter

from backend.models.stats import ForumStats
from backend.services import stats_service

router = APIRouter(tags=["stats"])


@router.get(
    "/stats",
    response_model=ForumStats,
    summary="Forum totals (users, topics, replies)",
)
def get_stats():
    return stats_service.get_totals()
