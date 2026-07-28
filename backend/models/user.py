"""
User ORM model for authentication and role-based access control.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin


def _new_user_id() -> str:
    return str(uuid.uuid4())


class UserRole:
    ADMIN = "ADMIN"
    PRESALES_ENGINEER = "PRESALES_ENGINEER"


class User(Base, TimestampMixin):
    """Application user with hashed password and role."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=_new_user_id,
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default=UserRole.PRESALES_ENGINEER)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
