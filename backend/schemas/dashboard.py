"""Pydantic schemas for dashboard analytics API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DashboardStatusItem(BaseModel):
    status: str
    count: int
    percentage: float


class DashboardRecentProposal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    client: str
    clientName: str | None = None
    engineer_name: str | None = None
    engineerName: str | None = None
    status: str = "Draft"
    engineering_score: int | None = None
    engineeringScore: int | None = None
    created_at: datetime | str | None = None
    createdAt: datetime | str | None = None


class DashboardActivityItem(BaseModel):
    id: str
    timestamp: datetime | str
    username: str
    action: str
    description: str


class DashboardTopClient(BaseModel):
    client: str
    total_proposals: int
    totalProposals: int | None = None


class DashboardEngineerPerformance(BaseModel):
    engineer_id: str | None = None
    engineerId: str | None = None
    engineer_name: str
    engineerName: str | None = None
    generated_proposals: int
    generatedProposals: int | None = None
    average_score: float | None = None
    averageScore: float | None = None
    approved_proposals: int
    approvedProposals: int | None = None


class DashboardResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    success: bool = True
    total_proposals: int
    engineers: int | None = None
    proposals_this_month: int
    average_score: float | None = None
    ready_count: int
    discovery_count: int
    proposal_status: list[DashboardStatusItem] = Field(default_factory=list)
    recent_proposals: list[DashboardRecentProposal] = Field(default_factory=list)
    recent_activity: list[DashboardActivityItem] = Field(default_factory=list)
    top_clients: list[DashboardTopClient] = Field(default_factory=list)
    engineer_performance: list[DashboardEngineerPerformance] = Field(default_factory=list)
