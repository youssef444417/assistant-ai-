"""
Pydantic schemas for authentication and user management.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: str | None = Field(default=None, description="ADMIN or PRESALES_ENGINEER (admin-only assignment)")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class AuthUserResponse(BaseModel):
    id: str
    fullName: str
    email: EmailStr
    role: str
    createdAt: datetime | str
    lastLogin: datetime | str | None = None


class AuthTokenResponse(BaseModel):
    success: bool = True
    accessToken: str
    tokenType: str = "bearer"
    user: AuthUserResponse


class LogoutResponse(BaseModel):
    success: bool = True
    message: str = "Logged out successfully."


class MeResponse(BaseModel):
    success: bool = True
    user: AuthUserResponse


class UserListResponse(BaseModel):
    success: bool = True
    users: list[AuthUserResponse]


class DeleteUserResponse(BaseModel):
    success: bool = True
    id: str
    message: str = "User deleted successfully."


class CreateUserRequest(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(..., description="ADMIN or PRESALES_ENGINEER")


class CreateUserResponse(BaseModel):
    success: bool = True
    user: AuthUserResponse
    message: str = "User created successfully."
