"""
SQLAlchemy declarative base and shared model mixins.

All ORM models inherit from `Base` so they register with the same
metadata object used by `Base.metadata.create_all()` at startup.
"""

from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """
    Declarative base class for every SQLAlchemy model.

    SQLAlchemy 2.0 uses DeclarativeBase instead of the older declarative_base().
    """


class TimestampMixin:
    """
    Reusable created/updated timestamp columns.

    Mixed into models that need audit timestamps without duplicating column definitions.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
