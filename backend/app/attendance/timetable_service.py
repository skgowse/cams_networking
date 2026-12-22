from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.rbac import CurrentPrincipal, RoleName, enforce_department_scope
from app.models.academic import (
    AcademicYear,
    Classroom,
    Department,
    Faculty,
    Section,
    Subject,
)
from app.models.attendance import (
    AttendanceSession,
    Period,
    TimetableEntry,
    TimetableVersion,
)
from app.models.identity import User
from app.schemas.timetable import (
    PeriodCreate,
    TimetableEntryCreate,
    TimetableEntryRead,
    TimetableEntryUpdate,
    TimetableSetupOptions,
    TimetableVersionCreate,
)
from app.services.audit import record_audit_log


def create_period(
    db: Session,
    *,
    college_id: str,
    payload: PeriodCreate,
    principal: CurrentPrincipal,
) -> Period:
    enforce_department_scope(principal, payload.department_id)
    if payload.end_time <= payload.start_time:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="end_time must be after start_time",
        )
    dept = db.get(Department, payload.department_id)
    if dept is None or dept.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Department not found in college"
        )

    period = Period(
        college_id=college_id,
        department_id=dept.id,
        period_number=payload.period_number,
        label=payload.label.strip(),
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    db.add(period)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Period number already exists for this department",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="timetable.period.created",
        resource_type="period",
        resource_id=period.id,
        after_state={"department_id": dept.id, "period_number": period.period_number},
    )
    db.commit()
    db.refresh(period)
    return period


def create_timetable_version(
    db: Session,
    *,
    college_id: str,
    payload: TimetableVersionCreate,
    principal: CurrentPrincipal,
) -> TimetableVersion:
    enforce_department_scope(principal, payload.department_id)
    dept = db.get(Department, payload.department_id)
    ay = db.get(AcademicYear, payload.academic_year_id)
    if dept is None or dept.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Department not found in college"
        )
    if ay is None or ay.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found in college"
        )

    max_ver = int(
        db.execute(
            select(func.coalesce(func.max(TimetableVersion.version_number), 0)).where(
                TimetableVersion.department_id == dept.id,
                TimetableVersion.academic_year_id == ay.id,
            )
        ).scalar_one()
    )
    if payload.activate:
        for existing in db.execute(
            select(TimetableVersion).where(
                TimetableVersion.department_id == dept.id,
                TimetableVersion.academic_year_id == ay.id,
                TimetableVersion.is_active,
            )
        ).scalars():
            existing.is_active = False

    tt_ver = TimetableVersion(
        college_id=college_id,
        department_id=dept.id,
        academic_year_id=ay.id,
        version_number=max_ver + 1,
        effective_from=payload.effective_from,
        is_active=payload.activate,
        created_by_user_id=principal.user_id,
    )
    db.add(tt_ver)
    db.flush()

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="timetable.version.created",
        resource_type="timetable_version",
        resource_id=tt_ver.id,
        after_state={"version_number": tt_ver.version_number, "is_active": tt_ver.is_active},
    )
    db.commit()
    db.refresh(tt_ver)
    return tt_ver


def _enrich_entries(db: Session, entries: list[TimetableEntry]) -> list[TimetableEntryRead]:
    if not entries:
        return []
    periods = {p.id: p for p in db.execute(select(Period)).scalars().all()}
    sections = {s.id: s for s in db.execute(select(Section)).scalars().all()}
    subjects = {s.id: s for s in db.execute(select(Subject)).scalars().all()}
    rooms = {c.id: c for c in db.execute(select(Classroom)).scalars().all()}
    fac_rows = db.execute(select(Faculty, User).join(User, User.id == Faculty.user_id)).all()
    fac_names = {f.id: u.full_name for f, u in fac_rows}

    out: list[TimetableEntryRead] = []
    for e in entries:
        p = periods.get(e.period_id)
        sec = sections.get(e.section_id)
        sub = subjects.get(e.subject_id)
        rm = rooms.get(e.classroom_id)
        read = TimetableEntryRead.model_validate(e)
        read.period_label = p.label if p else ""
        read.section_code = sec.code if sec else ""
        read.subject_code = sub.code if sub else ""
        read.subject_name = sub.name if sub else ""
        read.faculty_name = fac_names.get(e.faculty_id, "")
        read.classroom_label = f"{rm.building} / {rm.room_number}" if rm else ""
        out.append(read)
    return out


def _check_faculty_conflict(
    db: Session,
    *,
    timetable_version_id: str,
    day_of_week: int,
    period_id: str,
    faculty_id: str,
    exclude_entry_id: str | None = None,
) -> None:
    stmt = select(TimetableEntry).where(
        TimetableEntry.timetable_version_id == timetable_version_id,
        TimetableEntry.day_of_week == day_of_week,
        TimetableEntry.period_id == period_id,
        TimetableEntry.faculty_id == faculty_id,
        TimetableEntry.is_cancelled.is_(False),
    )
    if exclude_entry_id:
        stmt = stmt.where(TimetableEntry.id != exclude_entry_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Faculty double-booking conflict for this day and period",
        )


def create_timetable_entry(
    db: Session,
    *,
    college_id: str,
    payload: TimetableEntryCreate,
    principal: CurrentPrincipal,
) -> TimetableEntryRead:
    tt_ver = db.get(TimetableVersion, payload.timetable_version_id)
    if tt_ver is None or tt_ver.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Timetable version not found"
        )
    enforce_department_scope(principal, tt_ver.department_id)

    period = db.get(Period, payload.period_id)
    section = db.get(Section, payload.section_id)
    subject = db.get(Subject, payload.subject_id)
    faculty = db.get(Faculty, payload.faculty_id)
    classroom = db.get(Classroom, payload.classroom_id)

    for obj, label in (
        (period, "Period"),
        (section, "Section"),
        (subject, "Subject"),
        (faculty, "Faculty"),
        (classroom, "Classroom"),
    ):
        if obj is None or obj.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{label} does not exist in this college",
            )

    _check_faculty_conflict(
        db,
        timetable_version_id=tt_ver.id,
        day_of_week=payload.day_of_week,
        period_id=payload.period_id,
        faculty_id=payload.faculty_id,
    )

    entry = TimetableEntry(
        college_id=college_id,
        timetable_version_id=tt_ver.id,
        day_of_week=payload.day_of_week,
        period_id=payload.period_id,
        section_id=payload.section_id,
        subject_id=payload.subject_id,
        faculty_id=payload.faculty_id,
        classroom_id=payload.classroom_id,
        is_cancelled=False,
    )
    db.add(entry)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Section or classroom double-booking conflict for this slot",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="timetable.entry.created",
        resource_type="timetable_entry",
        resource_id=entry.id,
        after_state={
            "day_of_week": entry.day_of_week,
            "section_id": entry.section_id,
            "classroom_id": entry.classroom_id,
        },
    )
    db.commit()
    return _enrich_entries(db, [entry])[0]


def update_timetable_entry(
    db: Session,
    *,
    college_id: str,
    entry: TimetableEntry,
    payload: TimetableEntryUpdate,
    principal: CurrentPrincipal,
) -> TimetableEntryRead:
    tt_ver = db.get(TimetableVersion, entry.timetable_version_id)
    if tt_ver is None or tt_ver.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Timetable entry missing")
    enforce_department_scope(principal, tt_ver.department_id)

    before = {
        "faculty_id": entry.faculty_id,
        "classroom_id": entry.classroom_id,
        "is_cancelled": entry.is_cancelled,
    }
    if payload.faculty_id is not None:
        fac = db.get(Faculty, payload.faculty_id)
        if fac is None or fac.college_id != college_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid faculty")
        _check_faculty_conflict(
            db,
            timetable_version_id=entry.timetable_version_id,
            day_of_week=entry.day_of_week,
            period_id=entry.period_id,
            faculty_id=payload.faculty_id,
            exclude_entry_id=entry.id,
        )
        entry.faculty_id = payload.faculty_id
    if payload.classroom_id is not None:
        room = db.get(Classroom, payload.classroom_id)
        if room is None or room.college_id != college_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid classroom")
        entry.classroom_id = payload.classroom_id
    if payload.is_cancelled is not None:
        entry.is_cancelled = payload.is_cancelled

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Classroom conflict on updated timetable slot",
        ) from exc

    # Note: Existing AttendanceSession rows snapshot assigned_faculty_id & classroom_id
    # at creation time, so past approved/posted attendance is never silently mutated.
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="timetable.entry.updated",
        resource_type="timetable_entry",
        resource_id=entry.id,
        before_state=before,
        after_state={
            "faculty_id": entry.faculty_id,
            "classroom_id": entry.classroom_id,
            "is_cancelled": entry.is_cancelled,
            "past_approved_sessions_preserved": db.execute(
                select(func.count())
                .select_from(AttendanceSession)
                .where(AttendanceSession.timetable_entry_id == entry.id)
            ).scalar_one(),
        },
    )
    db.commit()
    return _enrich_entries(db, [entry])[0]


def get_setup_options(
    db: Session, *, college_id: str, principal: CurrentPrincipal
) -> TimetableSetupOptions:
    dept_stmt = select(Department).where(Department.college_id == college_id)
    if (
        RoleName.HOD in principal.roles
        and RoleName.SUPER_ADMIN not in principal.roles
        and RoleName.COLLEGE_ADMIN not in principal.roles
        and principal.department_id
    ):
        dept_stmt = dept_stmt.where(Department.id == principal.department_id)

    depts = db.execute(dept_stmt.order_by(Department.code)).scalars().all()
    ays = (
        db.execute(
            select(AcademicYear)
            .where(AcademicYear.college_id == college_id)
            .order_by(AcademicYear.start_date.desc())
        )
        .scalars()
        .all()
    )
    sections = (
        db.execute(select(Section).where(Section.college_id == college_id).order_by(Section.code))
        .scalars()
        .all()
    )
    subjects = (
        db.execute(select(Subject).where(Subject.college_id == college_id).order_by(Subject.code))
        .scalars()
        .all()
    )
    rooms = (
        db.execute(
            select(Classroom)
            .where(Classroom.college_id == college_id)
            .order_by(Classroom.building, Classroom.room_number)
        )
        .scalars()
        .all()
    )
    fac_rows = db.execute(
        select(Faculty, User)
        .join(User, User.id == Faculty.user_id)
        .where(Faculty.college_id == college_id)
        .order_by(Faculty.employee_code)
    ).all()

    return TimetableSetupOptions(
        departments=[{"id": d.id, "code": d.code, "name": d.name} for d in depts],
        academic_years=[
            {"id": a.id, "code": a.code, "label": a.label, "is_current": a.is_current}
            for a in ays
        ],
        sections=[
            {
                "id": s.id,
                "department_id": s.department_id,
                "academic_year_id": s.academic_year_id,
                "code": s.code,
                "semester": s.semester,
            }
            for s in sections
        ],
        subjects=[
            {"id": s.id, "department_id": s.department_id, "code": s.code, "name": s.name}
            for s in subjects
        ],
        classrooms=[
            {
                "id": c.id,
                "department_id": c.department_id,
                "label": f"{c.building} / {c.room_number}",
            }
            for c in rooms
        ],
        faculty=[
            {
                "id": f.id,
                "department_id": f.department_id,
                "employee_code": f.employee_code,
                "full_name": u.full_name,
            }
            for f, u in fac_rows
        ],
    )
