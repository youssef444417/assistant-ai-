"""
Proposal ORM model for persisted proposal history.
"""

from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin


def _new_proposal_id() -> str:
    return str(uuid.uuid4())


class ProposalStatus:
    DRAFT = "Draft"
    UNDER_REVIEW = "Under Review"
    APPROVED = "Approved"
    SENT_TO_CLIENT = "Sent to Client"
    ARCHIVED = "Archived"

    ALL = (DRAFT, UNDER_REVIEW, APPROVED, SENT_TO_CLIENT, ARCHIVED)

    TRANSITIONS: dict[str, tuple[str, ...]] = {
        DRAFT: (UNDER_REVIEW,),
        UNDER_REVIEW: (APPROVED, DRAFT),
        APPROVED: (SENT_TO_CLIENT, UNDER_REVIEW),
        SENT_TO_CLIENT: (ARCHIVED,),
        ARCHIVED: (),
    }

    @classmethod
    def allowed_transitions_from(cls, current: str) -> tuple[str, ...]:
        return cls.TRANSITIONS.get(current, ())

    @classmethod
    def is_valid_transition(cls, current: str, new: str) -> bool:
        if current == new:
            return True
        return new in cls.allowed_transitions_from(current)


class Proposal(Base, TimestampMixin):
    """Persisted technical proposal with linked PDF export and presales metadata."""

    __tablename__ = "proposals"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=_new_proposal_id,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    client: Mapped[str] = mapped_column(String(255), nullable=False, default="Client")
    engineer_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=ProposalStatus.DRAFT)
    project_size: Mapped[str | None] = mapped_column(String(64), nullable=True)
    complexity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    engineering_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    readiness: Mapped[str | None] = mapped_column(String(128), nullable=True)
    input_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposal_json: Mapped[str] = mapped_column(Text, nullable=False)
    presales_validation_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
