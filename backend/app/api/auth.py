from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jwt import PyJWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import login_rate_limiter
from app.core.rbac import CurrentPrincipal, RoleName, get_current_principal
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from app.db.session import get_db
from app.models.identity import Role, User, UserRole
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse, UserProfile
from app.services.audit import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _build_profile(db: Session, user: User) -> UserProfile:
    role_rows = (
        db.execute(
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id)
        )
        .scalars()
        .all()
    )
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        college_id=user.college_id,
        department_id=user.department_id,
        is_active=user.is_active,
        roles=[RoleName(r) for r in role_rows],
        last_login_at=user.last_login_at,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings = get_settings()
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"{client_host}:{payload.email.lower()}"
    retry_after = login_rate_limiter.is_limited(
        rate_key,
        max_attempts=settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
        window_sec=settings.LOGIN_RATE_LIMIT_WINDOW_SEC,
    )
    if retry_after > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.execute(
        select(User).where(User.email == payload.email.lower())
    ).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        login_rate_limiter.record_failure(
            rate_key, window_sec=settings.LOGIN_RATE_LIMIT_WINDOW_SEC
        )
        record_audit_log(
            db,
            actor_user_id=user.id if user else None,
            college_id=user.college_id if user else None,
            action="auth.login_failed",
            resource_type="user",
            resource_id=user.id if user else None,
            ip_address=client_host,
            after_state={"email": payload.email.lower()},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated",
        )

    login_rate_limiter.clear(rate_key)

    user.last_login_at = datetime.now(UTC)
    profile = _build_profile(db, user)
    role_values = [r.value for r in profile.roles]

    access = create_access_token(
        subject=user.id,
        roles=role_values,
        college_id=user.college_id,
        department_id=user.department_id,
    )
    refresh = create_refresh_token(subject=user.id)

    record_audit_log(
        db,
        actor_user_id=user.id,
        college_id=user.college_id,
        action="auth.login_success",
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=profile,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings = get_settings()
    try:
        decoded = decode_token(payload.refresh_token)
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from exc

    if decoded.get("type") != "refresh" or not decoded.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token payload",
        )

    user = db.get(User, str(decoded["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account unavailable",
        )

    profile = _build_profile(db, user)
    return TokenResponse(
        access_token=create_access_token(
            subject=user.id,
            roles=[r.value for r in profile.roles],
            college_id=user.college_id,
            department_id=user.department_id,
        ),
        refresh_token=create_refresh_token(subject=user.id),
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=profile,
    )


@router.get("/me", response_model=UserProfile)
def get_me(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    db: Session = Depends(get_db),
) -> UserProfile:
    user = db.get(User, principal.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account unavailable",
        )
    return _build_profile(db, user)
