"""Activity log API routes (admin only)."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query

from api.deps import require_admin
from models.user import User
from schemas.activity import ActivityLogItem, ActivityLogListResponse
from services.activity_service import list_activities

router = APIRouter(prefix="/activity", tags=["Activity Log"])


@router.get(
    "",
    response_model=ActivityLogListResponse,
    summary="List activity log entries (admin only)",
)
def list_activity_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100, alias="pageSize"),
    search: str | None = Query(None),
    action: str | None = Query(None),
    date: str | None = Query(None, description="Filter by date (YYYY-MM-DD)"),
    user_id: str | None = Query(None, alias="userId"),
    _admin: User = Depends(require_admin),
) -> ActivityLogListResponse:
    """Return paginated audit trail entries, newest first."""
    items, total = list_activities(
        page=page,
        page_size=page_size,
        search=search,
        action=action,
        date=date,
        user_id=user_id,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    serialized = [ActivityLogItem(**item) for item in items]
    return ActivityLogListResponse(
        success=True,
        data=serialized,
        page=page,
        page_size=page_size,
        pageSize=page_size,
        total=total,
        total_pages=total_pages,
        totalPages=total_pages,
    )
