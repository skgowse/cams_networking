import re
from dataclasses import dataclass, field
from io import BytesIO
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.imports.catalog import CATEGORY_SPECS
from app.imports.parser import sanitize_export_cell
from app.models import (
    AcademicYear,
    Camera,
    Classroom,
    Department,
    Faculty,
    NetworkDevice,
    NetworkSite,
    NvrDvrDevice,
    Period,
    Section,
    Student,
    Subject,
    TimetableEntry,
    TimetableVersion,
    User,
)
from app.models.enums import (
    CameraManufacturer,
    DuplicateStrategy,
    ImportCategory,
    ImportErrorCode,
    StreamProtocol,
)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_DAY_MAP = {
    "1": 1,
    "mon": 1,
    "monday": 1,
    "2": 2,
    "tue": 2,
    "tuesday": 2,
    "3": 3,
    "wed": 3,
    "wednesday": 3,
    "4": 4,
    "thu": 4,
    "thursday": 4,
    "5": 5,
    "fri": 5,
    "friday": 5,
    "6": 6,
    "sat": 6,
    "saturday": 6,
    "7": 7,
    "sun": 7,
    "sunday": 7,
}


@dataclass
class ValidatedRow:
    row_number: int
    raw_row: dict[str, Any]
    mapped_data: dict[str, Any]
    planned_action: str  # create | update | skip | error
    target_id: str | None = None
    errors: list[tuple[str | None, ImportErrorCode, str]] = field(default_factory=list)


def _parse_bool(raw: str, default: bool = False) -> bool | None:
    if not raw:
        return default
    val = raw.strip().lower()
    if val in {"true", "1", "yes", "y", "active"}:
        return True
    if val in {"false", "0", "no", "n", "inactive"}:
        return False
    return None


def _parse_int(raw: str, *, default: int | None = None) -> int | None:
    if not raw:
        return default
    try:
        return int(float(raw.strip())) if raw.strip().endswith(".0") else int(raw.strip())
    except ValueError:
        return None


def _apply_column_mapping(
    raw_row: dict[str, Any], column_mapping: dict[str, str]
) -> dict[str, str]:
    mapped: dict[str, str] = {}
    for source_col, target_field in column_mapping.items():
        if not target_field:
            continue
        val = str(raw_row.get(source_col, "") or "").strip()
        if val or target_field not in mapped:
            mapped[target_field] = val
    return mapped


def validate_import_rows(
    db: Session,
    *,
    college_id: str,
    category: ImportCategory,
    raw_rows: list[dict[str, Any]],
    column_mapping: dict[str, str],
    duplicate_strategy: DuplicateStrategy,
) -> list[ValidatedRow]:
    spec = CATEGORY_SPECS[category]
    required_keys = [f.key for f in spec.fields if f.required]

    # Preload college-scoped reference tables once for fast validation
    departments = {
        d.code.upper(): d
        for d in db.execute(select(Department).where(Department.college_id == college_id))
        .scalars()
        .all()
    }
    departments_by_id = {d.id: d for d in departments.values()}

    academic_years = {
        ay.code.upper(): ay
        for ay in db.execute(select(AcademicYear).where(AcademicYear.college_id == college_id))
        .scalars()
        .all()
    }
    sections_all = (
        db.execute(select(Section).where(Section.college_id == college_id)).scalars().all()
    )
    sections_by_key = {
        (s.department_id, s.academic_year_id, s.code.upper()): s for s in sections_all
    }
    subjects_all = (
        db.execute(select(Subject).where(Subject.college_id == college_id)).scalars().all()
    )
    subjects_by_key = {(s.department_id, s.code.upper()): s for s in subjects_all}
    classrooms_all = (
        db.execute(select(Classroom).where(Classroom.college_id == college_id)).scalars().all()
    )
    classrooms_by_loc = {(c.building.lower(), c.room_number.lower()): c for c in classrooms_all}
    network_sites = {
        s.code.upper(): s
        for s in db.execute(select(NetworkSite).where(NetworkSite.college_id == college_id))
        .scalars()
        .all()
    }
    network_devices = {
        d.hostname.lower(): d
        for d in db.execute(select(NetworkDevice).where(NetworkDevice.college_id == college_id))
        .scalars()
        .all()
    }
    nvrs_by_code = {
        n.code.upper(): n
        for n in db.execute(select(NvrDvrDevice).where(NvrDvrDevice.college_id == college_id))
        .scalars()
        .all()
    }
    cameras_by_code = {
        c.camera_code.upper(): c
        for c in db.execute(select(Camera).where(Camera.college_id == college_id)).scalars().all()
    }
    camera_nvr_channels = {
        (c.nvr_dvr_id, c.nvr_channel_number): c
        for c in cameras_by_code.values()
        if c.nvr_dvr_id and c.nvr_channel_number is not None
    }

    faculty_rows = db.execute(
        select(Faculty, User)
        .join(User, User.id == Faculty.user_id)
        .where(Faculty.college_id == college_id)
    ).all()
    faculty_by_code = {f.employee_code.upper(): (f, u) for f, u in faculty_rows}

    student_rows = db.execute(
        select(Student, User)
        .join(User, User.id == Student.user_id)
        .where(Student.college_id == college_id)
    ).all()
    students_by_roll = {s.roll_number.upper(): (s, u) for s, u in student_rows}

    all_users_by_email = {u.email.lower(): u for u in db.execute(select(User)).scalars().all()}

    periods_by_key = {
        (p.department_id, p.period_number): p
        for p in db.execute(select(Period).where(Period.college_id == college_id)).scalars().all()
    }
    tt_versions_active = {
        (v.department_id, v.academic_year_id): v
        for v in db.execute(
            select(TimetableVersion).where(
                TimetableVersion.college_id == college_id,
                TimetableVersion.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    }
    existing_tt_entries = (
        db.execute(
            select(TimetableEntry).where(
                TimetableEntry.college_id == college_id,
                TimetableEntry.is_cancelled.is_(False),
            )
        )
        .scalars()
        .all()
    )

    seen_batch_keys: set[Any] = set()
    seen_batch_emails: set[str] = set()
    seen_batch_nvr_channels: set[tuple[str, int]] = set()
    # Keep track of existing DB faculty/room/section slots separately from intra-batch keys
    db_faculty_slots: dict[tuple[str, int, str, str], TimetableEntry] = {
        (e.timetable_version_id, e.day_of_week, e.period_id, e.faculty_id): e
        for e in existing_tt_entries
    }
    db_room_slots: dict[tuple[str, int, str, str], TimetableEntry] = {
        (e.timetable_version_id, e.day_of_week, e.period_id, e.classroom_id): e
        for e in existing_tt_entries
    }
    db_section_slots: dict[tuple[str, int, str, str], TimetableEntry] = {
        (e.timetable_version_id, e.day_of_week, e.period_id, e.section_id): e
        for e in existing_tt_entries
    }
    seen_batch_faculty_slots: set[tuple[str, int, str, str]] = set()
    seen_batch_room_slots: set[tuple[str, int, str, str]] = set()
    seen_batch_section_slots: set[tuple[str, int, str, str]] = set()

    validated: list[ValidatedRow] = []

    for idx, raw_row in enumerate(raw_rows, start=2):
        mapped = _apply_column_mapping(raw_row, column_mapping)
        errs: list[tuple[str | None, ImportErrorCode, str]] = []

        for req_key in required_keys:
            if not mapped.get(req_key):
                errs.append(
                    (
                        req_key,
                        ImportErrorCode.VALIDATION,
                        f"Missing required field '{req_key}'.",
                    )
                )

        existing_id: str | None = None
        planned_action = "create"
        normalized: dict[str, Any] = dict(mapped)

        if not errs:
            if category == ImportCategory.DEPARTMENTS:
                code = mapped["code"].upper()
                name = mapped["name"]
                is_active = _parse_bool(mapped.get("is_active", ""), default=True)
                if is_active is None:
                    errs.append(
                        ("is_active", ImportErrorCode.VALIDATION, "Invalid boolean for is_active.")
                    )
                if code in seen_batch_keys:
                    errs.append(
                        (
                            "code",
                            ImportErrorCode.DUPLICATE,
                            f"Duplicate department code '{code}' in file.",
                        )
                    )
                else:
                    seen_batch_keys.add(code)
                    existing = departments.get(code)
                    if existing:
                        existing_id = existing.id
                normalized = {"code": code, "name": name, "is_active": bool(is_active)}

            elif category == ImportCategory.FACULTY:
                emp_code = mapped["employee_code"].upper()
                email = mapped["email"].lower()
                dept_code = mapped["department_code"].upper()
                if not _EMAIL_RE.match(email):
                    errs.append(
                        ("email", ImportErrorCode.VALIDATION, f"Invalid email format '{email}'.")
                    )
                dept = departments.get(dept_code)
                if dept is None:
                    errs.append(
                        (
                            "department_code",
                            ImportErrorCode.MISSING_FK,
                            f"Department '{dept_code}' not found in college.",
                        )
                    )
                if emp_code in seen_batch_keys:
                    errs.append(
                        (
                            "employee_code",
                            ImportErrorCode.DUPLICATE,
                            f"Duplicate faculty ID '{emp_code}' in file.",
                        )
                    )
                else:
                    seen_batch_keys.add(emp_code)
                if email in seen_batch_emails:
                    errs.append(
                        ("email", ImportErrorCode.DUPLICATE, f"Duplicate email '{email}' in file.")
                    )
                else:
                    seen_batch_emails.add(email)

                existing_pair = faculty_by_code.get(emp_code)
                if existing_pair:
                    existing_fac, existing_user = existing_pair
                    existing_id = existing_fac.id
                    email_owner = all_users_by_email.get(email)
                    if email_owner is not None and email_owner.id != existing_user.id:
                        errs.append(
                            (
                                "email",
                                ImportErrorCode.DUPLICATE,
                                f"Email '{email}' already belongs to another user.",
                            )
                        )
                elif email in all_users_by_email:
                    errs.append(
                        (
                            "email",
                            ImportErrorCode.DUPLICATE,
                            f"User account with email '{email}' already exists.",
                        )
                    )

                normalized = {
                    "employee_code": emp_code,
                    "full_name": mapped["full_name"],
                    "email": email,
                    "department_id": dept.id if dept else None,
                    "department_code": dept_code,
                    "designation": mapped.get("designation") or "Assistant Professor",
                    "ecap_faculty_id": mapped.get("ecap_faculty_id") or None,
                }

            elif category == ImportCategory.STUDENTS:
                roll = mapped["roll_number"].upper()
                email = mapped["email"].lower()
                dept_code = mapped["department_code"].upper()
                ay_code = mapped["academic_year_code"].upper()
                sec_code = mapped["section_code"].upper()

                if not _EMAIL_RE.match(email):
                    errs.append(
                        ("email", ImportErrorCode.VALIDATION, f"Invalid email format '{email}'.")
                    )
                dept = departments.get(dept_code)
                if dept is None:
                    errs.append(
                        (
                            "department_code",
                            ImportErrorCode.MISSING_FK,
                            f"Department '{dept_code}' not found.",
                        )
                    )
                ay = academic_years.get(ay_code)
                if ay is None:
                    errs.append(
                        (
                            "academic_year_code",
                            ImportErrorCode.MISSING_FK,
                            f"Academic year '{ay_code}' not found.",
                        )
                    )
                section = None
                if dept and ay:
                    section = sections_by_key.get((dept.id, ay.id, sec_code))
                    if section is None:
                        errs.append(
                            (
                                "section_code",
                                ImportErrorCode.MISSING_FK,
                                f"Section '{sec_code}' not found for {dept_code} / {ay_code}.",
                            )
                        )
                alt_ver = _parse_bool(
                    mapped.get("alternative_verification_required", ""), default=False
                )
                if alt_ver is None:
                    errs.append(
                        (
                            "alternative_verification_required",
                            ImportErrorCode.VALIDATION,
                            "Invalid boolean for alternative_verification_required.",
                        )
                    )
                if roll in seen_batch_keys:
                    errs.append(
                        (
                            "roll_number",
                            ImportErrorCode.DUPLICATE,
                            f"Duplicate roll number '{roll}' in file.",
                        )
                    )
                else:
                    seen_batch_keys.add(roll)
                if email in seen_batch_emails:
                    errs.append(
                        ("email", ImportErrorCode.DUPLICATE, f"Duplicate email '{email}' in file.")
                    )
                else:
                    seen_batch_emails.add(email)

                existing_pair = students_by_roll.get(roll)
                if existing_pair:
                    existing_stu, existing_user = existing_pair
                    existing_id = existing_stu.id
                    email_owner = all_users_by_email.get(email)
                    if email_owner is not None and email_owner.id != existing_user.id:
                        errs.append(
                            (
                                "email",
                                ImportErrorCode.DUPLICATE,
                                f"Email '{email}' belongs to another user.",
                            )
                        )
                elif email in all_users_by_email:
                    errs.append(
                        (
                            "email",
                            ImportErrorCode.DUPLICATE,
                            f"User email '{email}' already exists.",
                        )
                    )

                normalized = {
                    "roll_number": roll,
                    "full_name": mapped["full_name"],
                    "email": email,
                    "department_id": dept.id if dept else None,
                    "department_code": dept_code,
                    "academic_year_code": ay_code,
                    "section_id": section.id if section else None,
                    "section_code": sec_code,
                    "ecap_student_id": mapped.get("ecap_student_id") or None,
                    "alternative_verification_required": bool(alt_ver),
                }

            elif category == ImportCategory.CLASSROOMS:
                dept_code = mapped["department_code"].upper()
                building = mapped["building"].strip()
                room_number = mapped["room_number"].strip()
                dept = departments.get(dept_code)
                if dept is None:
                    errs.append(
                        (
                            "department_code",
                            ImportErrorCode.MISSING_FK,
                            f"Department '{dept_code}' not found.",
                        )
                    )
                campus_code = mapped.get("campus_code", "").upper()
                if campus_code and campus_code not in network_sites:
                    errs.append(
                        (
                            "campus_code",
                            ImportErrorCode.MISSING_FK,
                            f"Campus / network site '{campus_code}' not registered in college.",
                        )
                    )
                capacity = _parse_int(mapped.get("capacity", ""), default=60)
                if capacity is None or capacity <= 0 or capacity > 2000:
                    errs.append(
                        ("capacity", ImportErrorCode.VALIDATION, "Capacity must be 1..2000.")
                    )
                is_lab = _parse_bool(mapped.get("is_lab", ""), default=False)
                if is_lab is None:
                    errs.append(
                        ("is_lab", ImportErrorCode.VALIDATION, "Invalid boolean for is_lab.")
                    )
                loc_key = (building.lower(), room_number.lower())
                if loc_key in seen_batch_keys:
                    errs.append(
                        (
                            "room_number",
                            ImportErrorCode.DUPLICATE,
                            f"Duplicate classroom '{building} / {room_number}' in file.",
                        )
                    )
                else:
                    seen_batch_keys.add(loc_key)
                    existing = classrooms_by_loc.get(loc_key)
                    if existing:
                        existing_id = existing.id
                normalized = {
                    "department_id": dept.id if dept else None,
                    "department_code": dept_code,
                    "building": building,
                    "floor": mapped["floor"].strip(),
                    "room_number": room_number,
                    "campus_code": campus_code or None,
                    "capacity": capacity or 60,
                    "is_lab": bool(is_lab),
                }

            elif category == ImportCategory.SUBJECTS:
                dept_code = mapped["department_code"].upper()
                code = mapped["code"].upper()
                dept = departments.get(dept_code)
                if dept is None:
                    errs.append(
                        (
                            "department_code",
                            ImportErrorCode.MISSING_FK,
                            f"Department '{dept_code}' not found.",
                        )
                    )
                credits = _parse_int(mapped.get("credits", ""), default=3)
                if credits is None or credits < 0 or credits > 20:
                    errs.append(("credits", ImportErrorCode.VALIDATION, "Credits must be 0..20."))
                batch_key = (dept_code, code)
                if batch_key in seen_batch_keys:
                    errs.append(
                        (
                            "code",
                            ImportErrorCode.DUPLICATE,
                            f"Duplicate subject '{dept_code}/{code}' in file.",
                        )
                    )
                else:
                    seen_batch_keys.add(batch_key)
                    if dept:
                        existing = subjects_by_key.get((dept.id, code))
                        if existing:
                            existing_id = existing.id
                normalized = {
                    "department_id": dept.id if dept else None,
                    "department_code": dept_code,
                    "code": code,
                    "name": mapped["name"].strip(),
                    "credits": credits if credits is not None else 3,
                    "ecap_subject_code": mapped.get("ecap_subject_code") or None,
                }

            elif category == ImportCategory.TIMETABLE:
                dept_code = mapped["department_code"].upper()
                ay_code = mapped["academic_year_code"].upper()
                day_raw = mapped["day_of_week"].strip().lower()
                day_num = _DAY_MAP.get(day_raw)
                if day_num is None or day_num > 6:
                    errs.append(
                        (
                            "day_of_week",
                            ImportErrorCode.VALIDATION,
                            f"Invalid working day '{mapped['day_of_week']}'. Use 1-6 or Mon-Sat.",
                        )
                    )
                period_num = _parse_int(mapped["period_number"])
                if period_num is None or period_num <= 0:
                    errs.append(
                        (
                            "period_number",
                            ImportErrorCode.VALIDATION,
                            "Period number must be a positive integer.",
                        )
                    )

                dept = departments.get(dept_code)
                if dept is None:
                    errs.append(
                        (
                            "department_code",
                            ImportErrorCode.MISSING_FK,
                            f"Department '{dept_code}' not found.",
                        )
                    )
                ay = academic_years.get(ay_code)
                if ay is None:
                    errs.append(
                        (
                            "academic_year_code",
                            ImportErrorCode.MISSING_FK,
                            f"Academic year '{ay_code}' not found.",
                        )
                    )

                period = (
                    periods_by_key.get((dept.id, period_num)) if (dept and period_num) else None
                )
                if dept and period_num and period is None:
                    errs.append(
                        (
                            "period_number",
                            ImportErrorCode.MISSING_FK,
                            f"Period {period_num} not configured for department '{dept_code}'.",
                        )
                    )

                section = (
                    sections_by_key.get((dept.id, ay.id, mapped["section_code"].upper()))
                    if (dept and ay)
                    else None
                )
                if dept and ay and section is None:
                    errs.append(
                        (
                            "section_code",
                            ImportErrorCode.MISSING_FK,
                            f"Section '{mapped['section_code']}' missing in {dept_code}/{ay_code}.",
                        )
                    )

                subject = (
                    subjects_by_key.get((dept.id, mapped["subject_code"].upper())) if dept else None
                )
                if dept and subject is None:
                    errs.append(
                        (
                            "subject_code",
                            ImportErrorCode.MISSING_FK,
                            f"Subject '{mapped['subject_code']}' not found in {dept_code}.",
                        )
                    )

                fac_pair = faculty_by_code.get(mapped["employee_code"].upper())
                faculty = fac_pair[0] if fac_pair else None
                if faculty is None:
                    errs.append(
                        (
                            "employee_code",
                            ImportErrorCode.MISSING_FK,
                            f"Faculty '{mapped['employee_code']}' not found in college.",
                        )
                    )

                classroom = classrooms_by_loc.get(
                    (mapped["building"].strip().lower(), mapped["room_number"].strip().lower())
                )
                if classroom is None:
                    errs.append(
                        (
                            "room_number",
                            ImportErrorCode.MISSING_FK,
                            (
                                f"Classroom '{mapped['building']} / {mapped['room_number']}' "
                                "not found."
                            ),
                        )
                    )

                if (
                    not errs
                    and dept
                    and ay
                    and period
                    and section
                    and subject
                    and faculty
                    and classroom
                    and day_num
                ):
                    tt_ver = tt_versions_active.get((dept.id, ay.id))
                    ver_id = tt_ver.id if tt_ver else f"NEW_VER:{dept.id}:{ay.id}"
                    sec_slot = (ver_id, day_num, period.id, section.id)
                    fac_slot = (ver_id, day_num, period.id, faculty.id)
                    room_slot = (ver_id, day_num, period.id, classroom.id)

                    existing_sec = db_section_slots.get(sec_slot)
                    if existing_sec:
                        existing_id = existing_sec.id

                    # Intra-batch duplicate/conflict checks
                    if sec_slot in seen_batch_section_slots:
                        errs.append(
                            (
                                "section_code",
                                ImportErrorCode.TIMETABLE_CONFLICT,
                                (
                                    f"Duplicate section slot in file (Section {section.code}, "
                                    f"Day {day_num}, Period {period_num})."
                                ),
                            )
                        )
                    if fac_slot in seen_batch_faculty_slots:
                        errs.append(
                            (
                                "employee_code",
                                ImportErrorCode.TIMETABLE_CONFLICT,
                                (
                                    f"Faculty conflict in file ({faculty.employee_code}, "
                                    f"Day {day_num}, Period {period_num})."
                                ),
                            )
                        )
                    if room_slot in seen_batch_room_slots:
                        errs.append(
                            (
                                "room_number",
                                ImportErrorCode.TIMETABLE_CONFLICT,
                                (
                                    f"Classroom conflict in file "
                                    f"({classroom.building}/{classroom.room_number}, "
                                    f"Day {day_num}, Period {period_num})."
                                ),
                            )
                        )

                    # DB conflict checks (ignoring the exact row being updated when strategy=update)
                    db_fac_conflict = db_faculty_slots.get(fac_slot)
                    if db_fac_conflict and db_fac_conflict.id != existing_id:
                        errs.append(
                            (
                                "employee_code",
                                ImportErrorCode.TIMETABLE_CONFLICT,
                                (
                                    f"Faculty '{faculty.employee_code}' already assigned at "
                                    f"Day {day_num} Period {period_num}."
                                ),
                            )
                        )
                    db_room_conflict = db_room_slots.get(room_slot)
                    if db_room_conflict and db_room_conflict.id != existing_id:
                        errs.append(
                            (
                                "room_number",
                                ImportErrorCode.TIMETABLE_CONFLICT,
                                (
                                    f"Classroom '{classroom.building}/{classroom.room_number}' "
                                    f"occupied at Day {day_num} Period {period_num}."
                                ),
                            )
                        )

                    if not errs:
                        seen_batch_section_slots.add(sec_slot)
                        seen_batch_faculty_slots.add(fac_slot)
                        seen_batch_room_slots.add(room_slot)

                normalized = {
                    "department_id": dept.id if dept else None,
                    "department_code": dept_code,
                    "academic_year_id": ay.id if ay else None,
                    "academic_year_code": ay_code,
                    "day_of_week": day_num,
                    "period_id": period.id if period else None,
                    "period_number": period_num,
                    "section_id": section.id if section else None,
                    "section_code": mapped["section_code"].upper(),
                    "subject_id": subject.id if subject else None,
                    "subject_code": mapped["subject_code"].upper(),
                    "faculty_id": faculty.id if faculty else None,
                    "employee_code": mapped["employee_code"].upper(),
                    "classroom_id": classroom.id if classroom else None,
                    "building": mapped["building"].strip(),
                    "room_number": mapped["room_number"].strip(),
                }

            elif category == ImportCategory.NVR_DVRS:
                code = mapped["code"].upper()
                mfg_raw = (mapped.get("manufacturer") or CameraManufacturer.SIMULATED.value).lower()
                if mfg_raw not in {m.value for m in CameraManufacturer}:
                    errs.append(
                        (
                            "manufacturer",
                            ImportErrorCode.VALIDATION,
                            f"Unsupported manufacturer '{mfg_raw}'.",
                        )
                    )
                ch_count = _parse_int(mapped.get("channel_count", ""), default=16)
                if ch_count is None or ch_count < 1 or ch_count > 256:
                    errs.append(
                        (
                            "channel_count",
                            ImportErrorCode.VALIDATION,
                            "channel_count must be 1..256.",
                        )
                    )
                port = _parse_int(mapped.get("port", ""), default=554)
                if port is None or port < 1 or port > 65535:
                    errs.append(("port", ImportErrorCode.VALIDATION, "port must be 1..65535."))
                net_host = mapped.get("network_hostname", "").lower()
                net_dev = network_devices.get(net_host) if net_host else None
                if net_host and net_dev is None:
                    errs.append(
                        (
                            "network_hostname",
                            ImportErrorCode.MISSING_FK,
                            f"Network device '{net_host}' not registered.",
                        )
                    )
                if code in seen_batch_keys:
                    errs.append(
                        ("code", ImportErrorCode.DUPLICATE, f"Duplicate NVR code '{code}' in file.")
                    )
                else:
                    seen_batch_keys.add(code)
                    existing = nvrs_by_code.get(code)
                    if existing:
                        existing_id = existing.id

                normalized = {
                    "code": code,
                    "name": mapped["name"].strip(),
                    "manufacturer": mfg_raw,
                    "channel_count": ch_count or 16,
                    "network_device_id": net_dev.id if net_dev else None,
                    "host": mapped.get("host") or None,
                    "port": port or 554,
                }

            elif category == ImportCategory.CAMERAS:
                cam_code = mapped["camera_code"].upper()
                dept_code = mapped["department_code"].upper()
                dept = departments.get(dept_code)
                if dept is None:
                    errs.append(
                        (
                            "department_code",
                            ImportErrorCode.MISSING_FK,
                            f"Department '{dept_code}' not found.",
                        )
                    )
                classroom = classrooms_by_loc.get(
                    (mapped["building"].strip().lower(), mapped["room_number"].strip().lower())
                )
                if classroom is None:
                    errs.append(
                        (
                            "room_number",
                            ImportErrorCode.MISSING_FK,
                            (
                                f"Classroom '{mapped['building']} / {mapped['room_number']}' "
                                "not found."
                            ),
                        )
                    )
                elif dept and classroom.department_id != dept.id:
                    # Enforce department consistency if classroom belongs to another department
                    actual_dept = departments_by_id.get(classroom.department_id)
                    dept_label = actual_dept.code if actual_dept else classroom.department_id
                    errs.append(
                        (
                            "department_code",
                            ImportErrorCode.VALIDATION,
                            (
                                f"Classroom '{classroom.building}/{classroom.room_number}' "
                                f"belongs to department '{dept_label}'."
                            ),
                        )
                    )

                mfg_raw = (mapped.get("manufacturer") or CameraManufacturer.SIMULATED.value).lower()
                if mfg_raw not in {m.value for m in CameraManufacturer}:
                    errs.append(
                        (
                            "manufacturer",
                            ImportErrorCode.VALIDATION,
                            f"Unsupported manufacturer '{mfg_raw}'.",
                        )
                    )
                proto_raw = (mapped.get("protocol") or StreamProtocol.SIMULATED.value).lower()
                if proto_raw not in {p.value for p in StreamProtocol}:
                    errs.append(
                        (
                            "protocol",
                            ImportErrorCode.VALIDATION,
                            f"Unsupported protocol '{proto_raw}'.",
                        )
                    )

                nvr_code = mapped.get("nvr_code", "").upper()
                nvr = nvrs_by_code.get(nvr_code) if nvr_code else None
                if nvr_code and nvr is None:
                    errs.append(
                        ("nvr_code", ImportErrorCode.MISSING_FK, f"NVR/DVR '{nvr_code}' not found.")
                    )

                ch_num = _parse_int(mapped.get("nvr_channel_number", ""))
                if mapped.get("nvr_channel_number") and ch_num is None:
                    errs.append(
                        (
                            "nvr_channel_number",
                            ImportErrorCode.VALIDATION,
                            "NVR channel must be an integer.",
                        )
                    )
                if nvr and ch_num is not None:
                    if ch_num < 1 or ch_num > nvr.channel_count:
                        errs.append(
                            (
                                "nvr_channel_number",
                                ImportErrorCode.VALIDATION,
                                (
                                    f"Channel {ch_num} out of bounds for NVR '{nvr.code}' "
                                    f"(max {nvr.channel_count})."
                                ),
                            )
                        )

                interval = _parse_int(mapped.get("sample_interval_sec", ""), default=8)
                if interval is None or interval < 1 or interval > 300:
                    errs.append(
                        (
                            "sample_interval_sec",
                            ImportErrorCode.VALIDATION,
                            "sample_interval_sec must be 1..300.",
                        )
                    )

                if cam_code in seen_batch_keys:
                    errs.append(
                        (
                            "camera_code",
                            ImportErrorCode.DUPLICATE,
                            f"Duplicate camera code '{cam_code}' in file.",
                        )
                    )
                else:
                    seen_batch_keys.add(cam_code)
                    existing = cameras_by_code.get(cam_code)
                    if existing:
                        existing_id = existing.id

                if nvr and ch_num is not None:
                    nvr_ch_key = (nvr.id, ch_num)
                    if nvr_ch_key in seen_batch_nvr_channels:
                        errs.append(
                            (
                                "nvr_channel_number",
                                ImportErrorCode.DUPLICATE,
                                (
                                    f"NVR '{nvr.code}' channel {ch_num} assigned twice "
                                    "in uploaded file."
                                ),
                            )
                        )
                    else:
                        seen_batch_nvr_channels.add(nvr_ch_key)
                        conflict_cam = camera_nvr_channels.get(nvr_ch_key)
                        if conflict_cam and conflict_cam.id != existing_id:
                            errs.append(
                                (
                                    "nvr_channel_number",
                                    ImportErrorCode.DUPLICATE,
                                    (
                                        f"NVR '{nvr.code}' channel {ch_num} already registered "
                                        f"to camera '{conflict_cam.camera_code}'."
                                    ),
                                )
                            )

                normalized = {
                    "camera_code": cam_code,
                    "name": mapped["name"].strip(),
                    "department_id": dept.id if dept else None,
                    "department_code": dept_code,
                    "classroom_id": classroom.id if classroom else None,
                    "building": mapped["building"].strip(),
                    "room_number": mapped["room_number"].strip(),
                    "manufacturer": mfg_raw,
                    "protocol": proto_raw,
                    "nvr_dvr_id": nvr.id if nvr else None,
                    "nvr_code": nvr_code or None,
                    "nvr_channel_number": ch_num,
                    "sample_interval_sec": interval or 8,
                    "onvif_profile": mapped.get("onvif_profile") or None,
                }

        # Apply DuplicateStrategy if record already exists in DB
        if not errs and existing_id is not None:
            if duplicate_strategy == DuplicateStrategy.SKIP:
                planned_action = "skip"
            elif duplicate_strategy == DuplicateStrategy.UPDATE:
                planned_action = "update"
            elif duplicate_strategy == DuplicateStrategy.REJECT:
                planned_action = "error"
                errs.append(
                    (
                        None,
                        ImportErrorCode.DUPLICATE,
                        f"Duplicate record found (id={existing_id}); strategy is 'reject'.",
                    )
                )
        elif errs:
            planned_action = "error"

        validated.append(
            ValidatedRow(
                row_number=idx,
                raw_row=raw_row,
                mapped_data=normalized,
                planned_action=planned_action,
                target_id=existing_id,
                errors=errs,
            )
        )

    return validated


def build_error_report_bytes(errors: list[Any], file_format: str = "csv") -> tuple[bytes, str, str]:
    rows = [
        {
            "row_number": e.row_number,
            "field_name": sanitize_export_cell(e.field_name or ""),
            "error_code": e.error_code.value
            if hasattr(e.error_code, "value")
            else str(e.error_code),
            "error_message": sanitize_export_cell(e.error_message),
        }
        for e in errors
    ]
    df = pd.DataFrame(rows, columns=["row_number", "field_name", "error_code", "error_message"])
    fmt = file_format.lower().lstrip(".")
    if fmt == "xlsx":
        buf = BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Import Errors")
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "smartattend_import_errors.xlsx",
        )
    return (
        df.to_csv(index=False).encode("utf-8"),
        "text/csv; charset=utf-8",
        "smartattend_import_errors.csv",
    )
