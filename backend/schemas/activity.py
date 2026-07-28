"""Pydantic schemas for activity log API responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ActivityLogItem(BaseModel):
    id: str
    timestamp: datetime | str
    user_id: str | None = Field(default=None, description="Alias: userId")
    userId: str | None = None
    username: str
    role: str
    action: str
    entity_type: str | None = Field(default=None, description="Alias: entityType")
    entityType: str | None = None
    entity_id: str | None = Field(default=None, description="Alias: entityId")
    entityId: str | None = None
    description: str
    ip_address: str | None = Field(default=None, description="Alias: ipAddress")
    ipAddress: str | None = None
    metadata: dict[str, Any] | None = None


class ActivityLogListResponse(BaseModel):
    success: bool = True
    data: list[ActivityLogItem]
    page: int
    page_size: int = Field(..., description="Alias: pageSize")
    pageSize: int | None = None
    total: int
    total_pages: int = Field(..., description="Alias: totalPages")
    totalPages: int | None = None
