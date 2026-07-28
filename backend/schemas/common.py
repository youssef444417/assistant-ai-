"""
Shared Pydantic schemas used across multiple API endpoints.

Keeping response models here (instead of inline dicts) gives OpenAPI
accurate documentation and runtime response validation.
"""

from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    """Response body for the public root endpoint."""

    message: str = Field(..., examples=["AI Technical Offer Generator API"])
    status: str = Field(..., examples=["running"])


class HealthResponse(BaseModel):
    """Response body for the health-check endpoint."""

    status: str = Field(..., examples=["healthy"])


class TestAIResponse(BaseModel):
    """Response body for the AI smoke-test endpoint."""

    success: bool = Field(..., examples=[True])
    response: str = Field(..., examples=["Artificial intelligence is..."])


class ProposalGenerationResponse(BaseModel):
    """Response body for the AI proposal generation endpoint."""

    success: bool = Field(..., examples=[True])
    proposal: dict[str, object] = Field(..., examples=[{"title": "Enterprise Network Proposal"}])
    id: str | None = Field(default=None, description="Stored proposal UUID")
    error: str | None = Field(default=None, examples=["Invalid AI JSON output"])
