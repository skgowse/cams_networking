from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    get_current_principal,
    require_roles,
)
from app.db.session import get_db
from app.models.academic import Department
from app.models.college import College
from app.schemas.colleges import (
    CollegeCreate,
    CollegeRead,
    CollegeSummaryResources,
    CollegeUpdate,
    OnboardingAcademicsStepRequest,
    OnboardingAdminStepRequest,
    OnboardingCompleteRequest,
    OnboardingInfrastructureStepRequest,
)
from app.services.college_onboarding import (
    _serialize_college,
    complete_college_onboarding,
    create_college_with_onboarding,
    get_college_summary,
    provision_college_admin_step,
    setup_college_academics_step,
    setup_college_infrastructure_step,
    update_college_profile,
)

router = APIRouter(prefix="/colleges", tags=["Colleges & Onboarding"])


def _get_college_or_404(db: Session, college_id: str) -> College:
    college = db.get(College, college_id)
    if college is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")
    return college


@router.get("", response_model=list[CollegeRead])
def list_colleges(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    db: Session = Depends(get_db),
) -> list[CollegeRead]:
    stmt = select(College).order_by(College.created_at.desc())
    if RoleName.SUPER_ADMIN not in principal.roles:
        if not principal.college_id:
            return []
        stmt = stmt.where(College.id == principal.college_id)
    colleges = db.execute(stmt).scalars().all()
    return [_serialize_college(db, c) for c in colleges]


@router.post("", response_model=CollegeRead, status_code=status.HTTP_201_CREATED)
def register_college(
    payload: CollegeCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN))],
    db: Session = Depends(get_db),
) -> CollegeRead:
    return create_college_with_onboarding(
        db, payload=payload, actor_user_id=principal.user_id
    )


@router.get("/{college_id}", response_model=CollegeSummaryResources)
def get_college_details(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    db: Session = Depends(get_db),
) -> CollegeSummaryResources:
    enforce_college_scope(principal, college_id)
    college = _get_college_or_404(db, college_id)
    return get_college_summary(db, college)


@router.patch("/{college_id}", response_model=CollegeRead)
def patch_college(
    college_id: str,
    payload: CollegeUpdate,
    principal: Annotated[
        CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN))
    ],
    db: Session = Depends(get_db),
) -> CollegeRead:
    enforce_college_scope(principal, college_id)
    college = _get_college_or_404(db, college_id)
    return update_college_profile(
        db, college=college, payload=payload, actor_user_id=principal.user_id
    )


@router.get("/{college_id}/departments")
def list_college_departments(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    db: Session = Depends(get_db),
) -> list[dict]:
    enforce_college_scope(principal, college_id)
    _get_college_or_404(db, college_id)
    depts = (
        db.execute(
            select(Department).where(Department.college_id == college_id).order_by(Department.code)
        )
        .scalars()
        .all()
    )
    return [{"id": d.id, "code": d.code, "name": d.name, "is_active": d.is_active} for d in depts]


@router.post("/{college_id}/onboarding/admin", response_model=CollegeRead)
def onboarding_step_admin(
    college_id: str,
    payload: OnboardingAdminStepRequest,
    principal: Annotated[
        CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN))
    ],
    db: Session = Depends(get_db),
) -> CollegeRead:
    enforce_college_scope(principal, college_id)
    college = _get_college_or_404(db, college_id)
    return provision_college_admin_step(
        db, college=college, payload=payload, actor_user_id=principal.user_id
    )


@router.post("/{college_id}/onboarding/academics", response_model=CollegeRead)
def onboarding_step_academics(
    college_id: str,
    payload: OnboardingAcademicsStepRequest,
    principal: Annotated[
        CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN))
    ],
    db: Session = Depends(get_db),
) -> CollegeRead:
    enforce_college_scope(principal, college_id)
    college = _get_college_or_404(db, college_id)
    return setup_college_academics_step(
        db, college=college, payload=payload, actor_user_id=principal.user_id
    )


@router.post("/{college_id}/onboarding/infrastructure", response_model=CollegeRead)
def onboarding_step_infrastructure(
    college_id: str,
    payload: OnboardingInfrastructureStepRequest,
    principal: Annotated[
        CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN))
    ],
    db: Session = Depends(get_db),
) -> CollegeRead:
    enforce_college_scope(principal, college_id)
    college = _get_college_or_404(db, college_id)
    return setup_college_infrastructure_step(
        db, college=college, payload=payload, actor_user_id=principal.user_id
    )


@router.post("/{college_id}/onboarding/complete", response_model=CollegeRead)
def onboarding_step_complete(
    college_id: str,
    payload: OnboardingCompleteRequest,
    principal: Annotated[
        CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN))
    ],
    db: Session = Depends(get_db),
) -> CollegeRead:
    enforce_college_scope(principal, college_id)
    college = _get_college_or_404(db, college_id)
    return complete_college_onboarding(
        db, college=college, payload=payload, actor_user_id=principal.user_id
    )
