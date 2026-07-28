"""
Audit trail for proposal workflow status changes.

Prepared for a future Activity Log UI — each status transition is persisted
with previous/new values and who performed the update.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base


def _new_audit_id() -> str:
    return str(uuid.uuid4())


class ProposalStatusAudit(Base):
    """Immutable record of a proposal status transition."""

    __tablename__ = "proposal_status_audits"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=_new_audit_id,
    )
    proposal_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
