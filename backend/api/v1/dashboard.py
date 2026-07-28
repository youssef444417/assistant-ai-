"""Dashboard analytics API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from api.deps import get_current_user
from models.user import User
from schemas.dashboard import DashboardResponse
from services.dashboard_service import get_dashboard_stats

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "",
    response_model=DashboardResponse,
    summary="Get enterprise dashboard analytics",
)
def get_dashboard_route(
    current_user: User = Depends(get_current_user),
) -> DashboardResponse:
    """Return live management statistics calculated from SQLite."""
    payload = get_dashboard_stats(current_user)
    return DashboardResponse(**payload)
