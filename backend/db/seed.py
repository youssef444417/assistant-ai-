"""
Database seed helpers — initial administrator account for deployment.

Passwords are hashed via core.security (bcrypt) before storage; plain text is
never persisted.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import get_settings
from db.database import init_db
from db.session import SessionLocal
from models.user import User, UserRole
from services.user_service import create_user, get_user_by_email

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SeedResult:
    """Outcome of an admin seed operation."""

    created: bool
    email: str
    message: str


def ensure_admin_user(
    session: Session,
    *,
    full_name: str,
    email: str,
    password: str,
    role: str = UserRole.ADMIN,
) -> SeedResult:
    """
    Create the administrator account when it does not already exist.

    Idempotent: safe to run on every deployment; skips if the email is registered.
    """
    normalized_email = email.lower().strip()
    existing = get_user_by_email(session, normalized_email)
    if existing is not None:
        logger.info("Administrator already exists: %s (role=%s)", normalized_email, existing.role)
        return SeedResult(
            created=False,
            email=normalized_email,
            message=f"Administrator already exists: {normalized_email}",
        )

    user = create_user(
        session,
        full_name=full_name,
        email=normalized_email,
        password=password,
        role=role,
    )
    logger.info("Administrator created: %s (id=%s)", user.email, user.id)
    return SeedResult(
        created=True,
        email=user.email,
        message=f"Administrator created: {user.email}",
    )


def seed_default_admin() -> SeedResult:
    """
    Create the configured administrator when missing.

    Does not initialize database tables — call init_db() first when needed.
    """
    settings = get_settings()
    with SessionLocal() as session:
        return ensure_admin_user(
            session,
            full_name=settings.DEFAULT_ADMIN_FULL_NAME,
            email=settings.DEFAULT_ADMIN_EMAIL,
            password=settings.DEFAULT_ADMIN_PASSWORD,
            role=UserRole.ADMIN,
        )


def seed_admin_user() -> SeedResult:
    """
    Seed the configured administrator using settings from the environment.

    Ensures database tables exist, then creates the admin if missing.
    """
    init_db(seed_admin=False)
    return seed_default_admin()
