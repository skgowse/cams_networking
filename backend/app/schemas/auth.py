from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.core.rbac import RoleName


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20)


class UserProfile(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    college_id: str | None = None
    department_id: str | None = None
    is_active: bool
    roles: list[RoleName]
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserProfile
