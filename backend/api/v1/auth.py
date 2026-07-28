"""Authentication and user management API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from api.deps import get_current_user, get_current_user_optional, require_admin
from core.security import create_access_token
from db.session import get_db
from models.user import User, UserRole
from schemas.auth import (
    AuthTokenResponse,
    AuthUserResponse,
    CreateUserRequest,
    CreateUserResponse,
    DeleteUserResponse,
    LoginRequest,
    LogoutResponse,
    MeResponse,
    RegisterRequest,
    UserListResponse,
)
from services.activity_service import (
    ActivityAction,
    ActivityEntityType,
    extract_client_ip,
    log_activity_for_user,
)
from services.user_service import (
    AppError,
    authenticate_user,
    create_user,
    delete_user,
    list_users,
    user_to_dict,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _user_response(user: User) -> AuthUserResponse:
    return AuthUserResponse(**user_to_dict(user))


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    summary="Register a new user",
)
def register_route(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
) -> AuthTokenResponse:
    """
    Register a presales engineer account.

    Only administrators may assign the ADMIN role.
    """
    role = UserRole.PRESALES_ENGINEER
    if payload.role:
        if payload.role not in (UserRole.ADMIN, UserRole.PRESALES_ENGINEER):
            raise AppError("Invalid role.", status_code=400, code="INVALID_ROLE")
        if payload.role == UserRole.ADMIN:
            if current_user is None or current_user.role != UserRole.ADMIN:
                raise AppError(
                    "Only administrators can register admin users.",
                    status_code=403,
                    code="AUTHORIZATION_FAILED",
                )
        role = payload.role

    user = create_user(
        db,
        full_name=payload.fullName,
        email=str(payload.email),
        password=payload.password,
        role=role,
    )
    token = create_access_token(subject=user.id, extra_claims={"role": user.role})
    return AuthTokenResponse(accessToken=token, user=_user_response(user))


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    summary="Login with email and password",
)
def login_route(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    user = authenticate_user(db, email=str(payload.email), password=payload.password)
    token = create_access_token(subject=user.id, extra_claims={"role": user.role})
    log_activity_for_user(
        user,
        action=ActivityAction.LOGIN,
        entity_type=ActivityEntityType.USER,
        entity_id=user.id,
        description=f"{user.full_name} logged in",
        ip_address=extract_client_ip(request),
    )
    return AuthTokenResponse(accessToken=token, user=_user_response(user))


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Logout current user",
)
def logout_route(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> LogoutResponse:
    """Stateless JWT logout — client should discard the access token."""
    log_activity_for_user(
        current_user,
        action=ActivityAction.LOGOUT,
        entity_type=ActivityEntityType.USER,
        entity_id=current_user.id,
        description=f"{current_user.full_name} logged out",
        ip_address=extract_client_ip(request),
    )
    return LogoutResponse()


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get current authenticated user",
)
def me_route(current_user: User = Depends(get_current_user)) -> MeResponse:
    return MeResponse(user=_user_response(current_user))


@router.get(
    "/users",
    response_model=UserListResponse,
    summary="List all users (admin only)",
)
def list_users_route(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserListResponse:
    users = list_users(db)
    return UserListResponse(users=[_user_response(user) for user in users])


@router.post(
    "/users",
    response_model=CreateUserResponse,
    summary="Create a user (admin only)",
)
def create_user_route(
    payload: CreateUserRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CreateUserResponse:
    if payload.role not in (UserRole.ADMIN, UserRole.PRESALES_ENGINEER):
        raise AppError("Invalid role.", status_code=400, code="INVALID_ROLE")

    user = create_user(
        db,
        full_name=payload.fullName,
        email=str(payload.email),
        password=payload.password,
        role=payload.role,
    )
    role_label = "Administrator" if user.role == UserRole.ADMIN else "Presales Engineer"
    log_activity_for_user(
        admin,
        action=ActivityAction.CREATE_USER,
        entity_type=ActivityEntityType.USER,
        entity_id=user.id,
        description=f'{admin.full_name} created {role_label} "{user.full_name}"',
        ip_address=extract_client_ip(request),
        metadata={
            "createdUserId": user.id,
            "createdUserEmail": user.email,
            "createdUserRole": user.role,
        },
    )
    return CreateUserResponse(user=_user_response(user))


@router.delete(
    "/users/{user_id}",
    response_model=DeleteUserResponse,
    summary="Delete a user (admin only)",
)
def delete_user_route(
    user_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DeleteUserResponse:
    if user_id == admin.id:
        raise AppError("You cannot delete your own account.", status_code=400, code="INVALID_OPERATION")

    from services.user_service import get_user_by_id

    target = get_user_by_id(db, user_id)
    if target is None:
        raise AppError("User not found.", status_code=404, code="USER_NOT_FOUND")

    target_name = target.full_name
    target_email = target.email
    delete_user(db, user_id)

    log_activity_for_user(
        admin,
        action=ActivityAction.DELETE_USER,
        entity_type=ActivityEntityType.USER,
        entity_id=user_id,
        description=f'{admin.full_name} deleted user "{target_name}"',
        ip_address=extract_client_ip(request),
        metadata={
            "deletedUserId": user_id,
            "deletedUserEmail": target_email,
            "deletedUserName": target_name,
        },
    )
    return DeleteUserResponse(id=user_id)
