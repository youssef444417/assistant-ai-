"""
FastAPI dependencies for authentication and authorization.
"""

from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from core.security import decode_access_token
from db.session import get_db
from models.user import User, UserRole
from services.user_service import AuthenticationError, AuthorizationError, get_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    settings = get_settings()
    if settings.AUTH_DISABLED:
        user = None
        if settings.AUTH_DISABLED_USER_ID:
            user = get_user_by_id(db, settings.AUTH_DISABLED_USER_ID)
        if user is None:
            from services.user_service import get_user_by_email
            user = get_user_by_email(db, settings.DEFAULT_ADMIN_EMAIL)
        if user is None:
            raise AuthenticationError("Auth disabled but bootstrap user is missing.")
        return user

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication required.")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = payload.get("sub")
    except Exception as exc:
        raise AuthenticationError("Invalid or expired token.") from exc

    if not user_id:
        raise AuthenticationError("Invalid token payload.")

    user = get_user_by_id(db, str(user_id))
    if user is None:
        raise AuthenticationError("User not found.")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise AuthorizationError("Administrator access required.")
    return current_user


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    settings = get_settings()
    if settings.AUTH_DISABLED:
        return get_current_user(credentials, db)

    if credentials is None or credentials.scheme.lower() != "bearer":
        return None

    try:
        return get_current_user(credentials, db)
    except AuthenticationError:
        return None
