"""
User persistence and management service.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from core.exceptions import AppError
from core.security import hash_password, verify_password
from models.user import User, UserRole


class AuthenticationError(AppError):
    def __init__(self, message: str = "Invalid email or password.") -> None:
        super().__init__(message, status_code=401, code="AUTHENTICATION_FAILED")


class AuthorizationError(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(message, status_code=403, code="AUTHORIZATION_FAILED")


class UserAlreadyExistsError(AppError):
    def __init__(self, message: str = "A user with this email already exists.") -> None:
        super().__init__(message, status_code=409, code="USER_ALREADY_EXISTS")


class UserNotFoundError(AppError):
    def __init__(self, message: str = "User not found.") -> None:
        super().__init__(message, status_code=404, code="USER_NOT_FOUND")


def user_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "fullName": user.full_name,
        "email": user.email,
        "role": user.role,
        "createdAt": user.created_at.isoformat() if user.created_at else None,
        "lastLogin": user.last_login.isoformat() if user.last_login else None,
    }


def get_user_by_id(db: Session, user_id: str) -> User | None:
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(User.email == email.lower().strip()).first()


def list_users(db: Session) -> list[User]:
    return db.query(User).order_by(User.created_at.desc()).all()


def create_user(
    db: Session,
    *,
    full_name: str,
    email: str,
    password: str,
    role: str = UserRole.PRESALES_ENGINEER,
) -> User:
    normalized_email = email.lower().strip()
    if get_user_by_email(db, normalized_email):
        raise UserAlreadyExistsError()

    if role not in (UserRole.ADMIN, UserRole.PRESALES_ENGINEER):
        raise AppError("Invalid role.", status_code=400, code="INVALID_ROLE")

    user = User(
        full_name=full_name.strip(),
        email=normalized_email,
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        raise AuthenticationError()
    user.last_login = datetime.now(UTC)
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: str) -> None:
    user = get_user_by_id(db, user_id)
    if user is None:
        raise UserNotFoundError()
    db.delete(user)
    db.commit()


def count_users(db: Session) -> int:
    return db.query(User).count()


def clear_users() -> None:
    """Clear all users (useful for tests)."""
    from db.session import SessionLocal
    from models.user import User

    with SessionLocal() as session:
        session.query(User).delete()
        session.commit()
