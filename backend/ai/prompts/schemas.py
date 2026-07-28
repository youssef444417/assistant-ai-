"""
Pydantic schemas for structured AI output.

These models define the exact JSON shape returned by OpenAI
and validated before the result is passed to the service layer.
"""

from pydantic import BaseModel, Field


class TechnicalOfferSections(BaseModel):
    """Individual sections of a generated technical offer."""

    context: str = Field(..., description="Project Context")
    requirements: str = Field(..., description="Client Requirements")
    solution: str = Field(..., description="Proposed Solution")
    architecture: str = Field(..., description="Technical Architecture Description")
    implementation: str = Field(..., description="Implementation Plan")
    deployment: str = Field(..., description="Deployment Strategy")
    deliverables: str = Field(..., description="Deliverables")
    timeline: str = Field(..., description="Timeline")
    maintenance: str = Field(..., description="Maintenance & Support")
    conclusion: str = Field(..., description="Conclusion")


class TechnicalOfferResponse(BaseModel):
    """Top-level structured response for a generated technical offer."""

    title: str = Field(..., description="Professional title for the technical offer")
    sections: TechnicalOfferSections

    def to_dict(self) -> dict[str, str | dict[str, str]]:
        """Serialize to the public dictionary format expected by callers."""
        return {
            "title": self.title,
            "sections": self.sections.model_dump(),
        }
