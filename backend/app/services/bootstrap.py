from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import RoleName
from app.core.security import hash_password
from app.models.identity import Permission, Role, RolePermission, User, UserRole

ROLE_DEFINITIONS: dict[RoleName, tuple[str, list[str]]] = {
    RoleName.SUPER_ADMIN: (
        "Platform administrator across all onboarded colleges",
        [
            "platform:manage",
            "colleges:write",
            "users:write",
            "network:manage",
            "cctv:manage",
            "audit:read",
        ],
    ),
    RoleName.COLLEGE_ADMIN: (
        "College IT/operations administrator scoped to one college",
        [
            "college:manage",
            "users:college:write",
            "network:manage",
            "cctv:manage",
            "analytics:college:read",
        ],
    ),
    RoleName.PRINCIPAL: (
        "College principal with executive attendance oversight",
        ["analytics:college:read", "departments:read"],
    ),
    RoleName.HOD: (
        "Head of Department managing department timetable and oversight",
        ["department:manage", "timetable:write", "analytics:department:read"],
    ),
    RoleName.NETWORK_ENGINEER: (
        "Infrastructure engineer managing switches, VLANs, NVRs, and camera connectivity",
        ["network:manage", "cctv:health:read", "monitoring:read"],
    ),
    RoleName.FACULTY: (
        "Faculty verifying, approving, and submitting assigned class attendance to eCAP",
        ["attendance:verify", "attendance:approve", "attendance:submit_ecap"],
    ),
    RoleName.STUDENT: (
        "Student viewing personal attendance and submitting correction requests",
        ["attendance:self:read", "corrections:request"],
    ),
}


def seed_roles_and_permissions(db: Session) -> dict[str, Role]:
    existing_perms = {p.code: p for p in db.execute(select(Permission)).scalars().all()}
    existing_roles = {r.name: r for r in db.execute(select(Role)).scalars().all()}

    for role_enum, (desc, perm_codes) in ROLE_DEFINITIONS.items():
        role = existing_roles.get(role_enum.value)
        if role is None:
            role = Role(name=role_enum.value, description=desc)
            db.add(role)
            db.flush()
            existing_roles[role.name] = role

        current_perm_ids = {
            rp.permission_id
            for rp in db.execute(
                select(RolePermission).where(RolePermission.role_id == role.id)
            )
            .scalars()
            .all()
        }
        for code in perm_codes:
            perm = existing_perms.get(code)
            if perm is None:
                perm = Permission(code=code, description=code)
                db.add(perm)
                db.flush()
                existing_perms[code] = perm
            if perm.id not in current_perm_ids:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    db.commit()
    return existing_roles


def ensure_initial_super_admin(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
) -> User:
    roles = seed_roles_and_permissions(db)
    user = db.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
    if user is None:
        user = User(
            email=email.lower(),
            full_name=full_name,
            password_hash=hash_password(password),
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=roles[RoleName.SUPER_ADMIN.value].id))
        db.commit()
        db.refresh(user)
    return user
