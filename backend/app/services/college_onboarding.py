from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.rbac import RoleName
from app.core.security import hash_password
from app.models.academic import AcademicYear, Classroom, Department
from app.models.college import College, CollegeOnboardingStep
from app.models.identity import User, UserRole
from app.models.networking import NetworkSite, NetworkVlan
from app.models.operations import SystemSetting
from app.schemas.colleges import (
    CollegeCreate,
    CollegeRead,
    CollegeSummaryResources,
    CollegeUpdate,
    OnboardingAcademicsStepRequest,
    OnboardingAdminStepRequest,
    OnboardingCompleteRequest,
    OnboardingInfrastructureStepRequest,
    OnboardingStepRead,
)
from app.services.audit import record_audit_log
from app.services.bootstrap import seed_roles_and_permissions

CANONICAL_ONBOARDING_STEPS: list[tuple[str, int]] = [
    ("college_profile", 1),
    ("college_admin", 2),
    ("academic_setup", 3),
    ("network_cctv_policy", 4),
    ("ecap_governance", 5),
]


def _serialize_college(db: Session, college: College) -> CollegeRead:
    steps = list(
        db.execute(
            select(CollegeOnboardingStep)
            .where(CollegeOnboardingStep.college_id == college.id)
            .order_by(CollegeOnboardingStep.step_order)
        )
        .scalars()
        .all()
    )
    completed = sum(1 for s in steps if s.is_completed)
    total = len(steps) or len(CANONICAL_ONBOARDING_STEPS)
    progress = int((completed / total) * 100)
    return CollegeRead(
        id=college.id,
        code=college.code,
        name=college.name,
        city=college.city,
        state=college.state,
        ecap_portal_type=college.ecap_portal_type,
        onboarding_completed=college.onboarding_completed,
        is_active=college.is_active,
        created_at=college.created_at,
        steps=[OnboardingStepRead.model_validate(s) for s in steps],
        progress_percent=progress,
    )


def _mark_step_complete(db: Session, college_id: str, step_key: str) -> None:
    step = db.execute(
        select(CollegeOnboardingStep).where(
            CollegeOnboardingStep.college_id == college_id,
            CollegeOnboardingStep.step_key == step_key,
        )
    ).scalar_one_or_none()
    if step is not None:
        step.is_completed = True
        step.completed_at = datetime.now(UTC)


def create_college_with_onboarding(
    db: Session,
    *,
    payload: CollegeCreate,
    actor_user_id: str,
) -> CollegeRead:
    college = College(
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        city=payload.city.strip() if payload.city else None,
        state=payload.state.strip() if payload.state else None,
        ecap_portal_type=payload.ecap_portal_type.strip(),
        onboarding_completed=False,
    )
    db.add(college)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="College code already exists",
        ) from exc

    now = datetime.now(UTC)
    for key, order in CANONICAL_ONBOARDING_STEPS:
        is_first = key == "college_profile"
        db.add(
            CollegeOnboardingStep(
                college_id=college.id,
                step_key=key,
                step_order=order,
                is_completed=is_first,
                completed_at=now if is_first else None,
            )
        )

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college.id,
        action="college.created",
        resource_type="college",
        resource_id=college.id,
        after_state={"code": college.code, "name": college.name},
    )
    db.commit()
    db.refresh(college)
    return _serialize_college(db, college)


def update_college_profile(
    db: Session,
    *,
    college: College,
    payload: CollegeUpdate,
    actor_user_id: str,
) -> CollegeRead:
    before = {"name": college.name, "is_active": college.is_active}
    if payload.name is not None:
        college.name = payload.name.strip()
    if payload.city is not None:
        college.city = payload.city.strip()
    if payload.state is not None:
        college.state = payload.state.strip()
    if payload.ecap_portal_type is not None:
        college.ecap_portal_type = payload.ecap_portal_type.strip()
    if payload.is_active is not None:
        college.is_active = payload.is_active

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college.id,
        action="college.updated",
        resource_type="college",
        resource_id=college.id,
        before_state=before,
        after_state={"name": college.name, "is_active": college.is_active},
    )
    db.commit()
    db.refresh(college)
    return _serialize_college(db, college)


def provision_college_admin_step(
    db: Session,
    *,
    college: College,
    payload: OnboardingAdminStepRequest,
    actor_user_id: str,
) -> CollegeRead:
    roles = seed_roles_and_permissions(db)
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        college_id=college.id,
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email address is already registered",
        ) from exc

    db.add(UserRole(user_id=user.id, role_id=roles[RoleName.COLLEGE_ADMIN.value].id))
    _mark_step_complete(db, college.id, "college_admin")

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college.id,
        action="college.onboarding.admin_provisioned",
        resource_type="user",
        resource_id=user.id,
        after_state={"email": user.email, "role": RoleName.COLLEGE_ADMIN.value},
    )
    db.commit()
    return _serialize_college(db, college)


def setup_college_academics_step(
    db: Session,
    *,
    college: College,
    payload: OnboardingAcademicsStepRequest,
    actor_user_id: str,
) -> CollegeRead:
    if payload.end_date <= payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date must be after start_date",
        )

    existing_ay = db.execute(
        select(AcademicYear).where(
            AcademicYear.college_id == college.id,
            AcademicYear.code == payload.academic_year_code.strip(),
        )
    ).scalar_one_or_none()
    if existing_ay is None:
        for ay_curr in db.execute(
            select(AcademicYear).where(
                AcademicYear.college_id == college.id, AcademicYear.is_current
            )
        ).scalars():
            ay_curr.is_current = False
        db.add(
            AcademicYear(
                college_id=college.id,
                code=payload.academic_year_code.strip(),
                label=payload.academic_year_label.strip(),
                start_date=payload.start_date,
                end_date=payload.end_date,
                is_current=True,
            )
        )

    dept_by_code: dict[str, Department] = {
        d.code: d
        for d in db.execute(
            select(Department).where(Department.college_id == college.id)
        )
        .scalars()
        .all()
    }
    for dept_in in payload.departments:
        code = dept_in.code.strip().upper()
        if code not in dept_by_code:
            dept = Department(college_id=college.id, code=code, name=dept_in.name.strip())
            db.add(dept)
            db.flush()
            dept_by_code[code] = dept

    for room_in in payload.classrooms:
        dept = dept_by_code.get(room_in.department_code.strip().upper())
        if dept is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown department_code '{room_in.department_code}' for classroom",
            )
        existing_room = db.execute(
            select(Classroom).where(
                Classroom.college_id == college.id,
                Classroom.building == room_in.building.strip(),
                Classroom.room_number == room_in.room_number.strip().upper(),
            )
        ).scalar_one_or_none()
        if existing_room is None:
            db.add(
                Classroom(
                    college_id=college.id,
                    department_id=dept.id,
                    building=room_in.building.strip(),
                    floor=room_in.floor.strip(),
                    room_number=room_in.room_number.strip().upper(),
                    capacity=room_in.capacity,
                )
            )

    _mark_step_complete(db, college.id, "academic_setup")
    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college.id,
        action="college.onboarding.academics_configured",
        resource_type="college",
        resource_id=college.id,
        after_state={
            "academic_year": payload.academic_year_code,
            "departments": [d.code.upper() for d in payload.departments],
            "classrooms_added": len(payload.classrooms),
        },
    )
    db.commit()
    return _serialize_college(db, college)


def setup_college_infrastructure_step(
    db: Session,
    *,
    college: College,
    payload: OnboardingInfrastructureStepRequest,
    actor_user_id: str,
) -> CollegeRead:
    site = db.execute(
        select(NetworkSite).where(
            NetworkSite.college_id == college.id,
            NetworkSite.code == payload.site_code.strip().upper(),
        )
    ).scalar_one_or_none()
    if site is None:
        site = NetworkSite(
            college_id=college.id,
            code=payload.site_code.strip().upper(),
            name=payload.site_name.strip(),
            building=payload.building.strip() if payload.building else None,
        )
        db.add(site)
        db.flush()

    vlan = db.execute(
        select(NetworkVlan).where(
            NetworkVlan.college_id == college.id,
            NetworkVlan.vlan_tag == payload.cctv_vlan_tag,
        )
    ).scalar_one_or_none()
    if vlan is None:
        db.add(
            NetworkVlan(
                college_id=college.id,
                site_id=site.id,
                vlan_tag=payload.cctv_vlan_tag,
                name=payload.cctv_vlan_name.strip(),
                subnet_cidr=payload.subnet_cidr.strip(),
                purpose="cctv",
            )
        )

    setting_key = f"college:{college.id}:cctv_policy"
    setting = db.execute(
        select(SystemSetting).where(SystemSetting.key == setting_key)
    ).scalar_one_or_none()
    policy_val = {
        "default_cctv_vendor": payload.default_cctv_vendor.value,
        "frontend_direct_camera_access": False,
        "networking_decoupled_from_ai": True,
    }
    if setting is None:
        db.add(
            SystemSetting(
                key=setting_key,
                value_json=policy_val,
                description="College-specific vendor-agnostic CCTV and network policy",
            )
        )
    else:
        setting.value_json = policy_val

    _mark_step_complete(db, college.id, "network_cctv_policy")
    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college.id,
        action="college.onboarding.infrastructure_configured",
        resource_type="college",
        resource_id=college.id,
        after_state={
            "site_code": site.code,
            "vlan_tag": payload.cctv_vlan_tag,
            "vendor": payload.default_cctv_vendor.value,
        },
    )
    db.commit()
    return _serialize_college(db, college)


def complete_college_onboarding(
    db: Session,
    *,
    college: College,
    payload: OnboardingCompleteRequest,
    actor_user_id: str,
) -> CollegeRead:
    if not payload.confirm_faculty_approval_governance:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Mandatory faculty-approval governance must be confirmed to activate college.",
        )

    college.ecap_portal_type = payload.ecap_portal_type.strip()
    college.onboarding_completed = True
    _mark_step_complete(db, college.id, "ecap_governance")

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college.id,
        action="college.onboarding.completed",
        resource_type="college",
        resource_id=college.id,
        after_state={
            "ecap_portal_type": college.ecap_portal_type,
            "ai_can_submit_to_ecap": False,
        },
    )
    db.commit()
    db.refresh(college)
    return _serialize_college(db, college)


def get_college_summary(db: Session, college: College) -> CollegeSummaryResources:
    def _count(model) -> int:
        return int(
            db.execute(
                select(func.count()).select_from(model).where(model.college_id == college.id)
            ).scalar_one()
        )

    return CollegeSummaryResources(
        college=_serialize_college(db, college),
        departments_count=_count(Department),
        academic_years_count=_count(AcademicYear),
        classrooms_count=_count(Classroom),
        network_sites_count=_count(NetworkSite),
        network_vlans_count=_count(NetworkVlan),
        users_count=_count(User),
    )
