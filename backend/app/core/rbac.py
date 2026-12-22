from enum import StrEnum
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from pydantic import BaseModel

from app.core.security import decode_token


class RoleName(StrEnum):
    SUPER_ADMIN = "super_admin"
    COLLEGE_ADMIN = "college_admin"
    PRINCIPAL = "principal"
    HOD = "hod"
    NETWORK_ENGINEER = "network_engineer"
    FACULTY = "faculty"
    STUDENT = "student"


class CurrentPrincipal(BaseModel):
    user_id: str
    roles: list[RoleName]
    college_id: str | None = None
    department_id: str | None = None


_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> CurrentPrincipal:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
        )
    try:
        payload = decode_token(credentials.credentials)
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token payload",
        )

    return CurrentPrincipal(
        user_id=str(payload["sub"]),
        roles=[RoleName(r) for r in payload.get("roles", [])],
        college_id=payload.get("college_id"),
        department_id=payload.get("department_id"),
    )


def require_roles(*allowed_roles: RoleName):
    def _dependency(
        principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    ) -> CurrentPrincipal:
        if not any(role in allowed_roles for role in principal.roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this operation",
            )
        return principal

    return _dependency


def enforce_college_scope(principal: CurrentPrincipal, target_college_id: str) -> None:
    """Enforces multi-college tenant isolation."""
    if RoleName.SUPER_ADMIN in principal.roles:
        return
    if principal.college_id != target_college_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-college access is prohibited",
        )


def enforce_department_scope(principal: CurrentPrincipal, target_department_id: str) -> None:
    if any(
        r in principal.roles
        for r in (RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.PRINCIPAL)
    ):
        return
    if principal.department_id != target_department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-department access is prohibited",
        )
