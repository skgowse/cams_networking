from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attendance.timetable_service import (
    _enrich_entries,
    create_period,
    create_timetable_entry,
    create_timetable_version,
    get_setup_options,
    update_timetable_entry,
)
from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    require_roles,
)
from app.db.session import get_db
from app.models.attendance import Period, TimetableEntry, TimetableVersion
from app.models.college import College
from app.schemas.timetable import (
    PeriodCreate,
    PeriodRead,
    TimetableEntryCreate,
    TimetableEntryRead,
    TimetableEntryUpdate,
    TimetableSetupOptions,
    TimetableVersionCreate,
    TimetableVersionRead,
)

router = APIRouter(prefix="/timetable/colleges/{college_id}", tags=["Dynamic Timetable"])

HOD_MANAGE_ROLES = (RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.HOD)


def _require_college(db: Session, college_id: str) -> None:
    if db.get(College, college_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")


@router.get("/setup-options", response_model=TimetableSetupOptions)
def list_setup_options(
    college_id: str,
    principal: Annotated[
        CurrentPrincipal,
        Depends(
            require_roles(
                RoleName.SUPER_ADMIN,
                RoleName.COLLEGE_ADMIN,
                RoleName.PRINCIPAL,
                RoleName.HOD,
                RoleName.FACULTY,
            )
        ),
    ],
    db: Session = Depends(get_db),
) -> TimetableSetupOptions:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return get_setup_options(db, college_id=college_id, principal=principal)


@router.get("/periods", response_model=list[PeriodRead])
def list_periods(
    college_id: str,
    principal: Annotated[
        CurrentPrincipal,
        Depends(
            require_roles(
                RoleName.SUPER_ADMIN,
                RoleName.COLLEGE_ADMIN,
                RoleName.PRINCIPAL,
                RoleName.HOD,
                RoleName.FACULTY,
                RoleName.STUDENT,
            )
        ),
    ],
    department_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Period]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    stmt = (
        select(Period)
        .where(Period.college_id == college_id)
        .order_by(Period.period_number)
    )
    if department_id:
        stmt = stmt.where(Period.department_id == department_id)
    elif RoleName.HOD in principal.roles and principal.department_id:
        stmt = stmt.where(Period.department_id == principal.department_id)
    return list(db.execute(stmt).scalars().all())


@router.post("/periods", response_model=PeriodRead, status_code=status.HTTP_201_CREATED)
def add_period(
    college_id: str,
    payload: PeriodCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*HOD_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> Period:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_period(db, college_id=college_id, payload=payload, principal=principal)


@router.get("/versions", response_model=list[TimetableVersionRead])
def list_versions(
    college_id: str,
    principal: Annotated[
        CurrentPrincipal,
        Depends(
            require_roles(
                RoleName.SUPER_ADMIN,
                RoleName.COLLEGE_ADMIN,
                RoleName.PRINCIPAL,
                RoleName.HOD,
                RoleName.FACULTY,
            )
        ),
    ],
    department_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TimetableVersion]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    stmt = (
        select(TimetableVersion)
        .where(TimetableVersion.college_id == college_id)
        .order_by(TimetableVersion.version_number.desc())
    )
    if department_id:
        stmt = stmt.where(TimetableVersion.department_id == department_id)
    elif RoleName.HOD in principal.roles and principal.department_id:
        stmt = stmt.where(TimetableVersion.department_id == principal.department_id)
    return list(db.execute(stmt).scalars().all())


@router.post(
    "/versions", response_model=TimetableVersionRead, status_code=status.HTTP_201_CREATED
)
def add_version(
    college_id: str,
    payload: TimetableVersionCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*HOD_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> TimetableVersion:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_timetable_version(
        db, college_id=college_id, payload=payload, principal=principal
    )


@router.get("/entries", response_model=list[TimetableEntryRead])
def list_entries(
    college_id: str,
    principal: Annotated[
        CurrentPrincipal,
        Depends(
            require_roles(
                RoleName.SUPER_ADMIN,
                RoleName.COLLEGE_ADMIN,
                RoleName.PRINCIPAL,
                RoleName.HOD,
                RoleName.FACULTY,
                RoleName.STUDENT,
            )
        ),
    ],
    timetable_version_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TimetableEntryRead]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    stmt = (
        select(TimetableEntry)
        .where(TimetableEntry.college_id == college_id)
        .order_by(TimetableEntry.day_of_week)
    )
    if timetable_version_id:
        stmt = stmt.where(TimetableEntry.timetable_version_id == timetable_version_id)
    entries = list(db.execute(stmt).scalars().all())
    return _enrich_entries(db, entries)


@router.post("/entries", response_model=TimetableEntryRead, status_code=status.HTTP_201_CREATED)
def add_entry(
    college_id: str,
    payload: TimetableEntryCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*HOD_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> TimetableEntryRead:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_timetable_entry(
        db, college_id=college_id, payload=payload, principal=principal
    )


@router.patch("/entries/{entry_id}", response_model=TimetableEntryRead)
def patch_entry(
    college_id: str,
    entry_id: str,
    payload: TimetableEntryUpdate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*HOD_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> TimetableEntryRead:
    enforce_college_scope(principal, college_id)
    entry = db.get(TimetableEntry, entry_id)
    if entry is None or entry.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Timetable entry not found"
        )
    return update_timetable_entry(
        db, college_id=college_id, entry=entry, payload=payload, principal=principal
    )
