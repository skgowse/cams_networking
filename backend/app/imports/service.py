import secrets
from datetime import UTC, date, datetime
from io import BytesIO
from typing import Any

import pandas as pd
from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.cctv.adapters import encrypt_device_secret_payload
from app.core.config import get_settings
from app.core.rbac import CurrentPrincipal, RoleName
from app.core.security import hash_password
from app.imports.catalog import CATEGORY_SPECS, auto_map_columns
from app.imports.parser import parse_upload_bytes, sanitize_export_cell
from app.imports.validator import ValidatedRow, validate_import_rows
from app.models import (
    AcademicYear,
    AttendanceRecord,
    AttendanceSession,
    Camera,
    Classroom,
    Department,
    Faculty,
    ImportError,
    ImportFile,
    ImportHistory,
    ImportJob,
    ImportMapping,
    NvrDvrDevice,
    Period,
    Role,
    Section,
    Student,
    Subject,
    TimetableEntry,
    TimetableVersion,
    User,
    UserRole,
)
from app.models.enums import (
    CameraManufacturer,
    DeviceStatus,
    DuplicateStrategy,
    ImportCategory,
    ImportJobStatus,
    StreamProtocol,
)
from app.schemas.imports import (
    ImportConfirmRequest,
    ImportErrorRead,
    ImportJobRead,
    ImportMappingApplyRequest,
    ImportMappingSaveRequest,
    ImportRollbackResponse,
    ImportRowPreviewItem,
    ImportValidationResponse,
)
from app.services.audit import record_audit_log
from app.services.bootstrap import seed_roles_and_permissions


def _get_job_for_college(db: Session, college_id: str, job_id: str) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if job is None or job.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import job not found")
    return job


def _get_file_for_job(db: Session, job_id: str) -> ImportFile:
    imp_file = db.execute(
        select(ImportFile).where(ImportFile.job_id == job_id)
    ).scalar_one_or_none()
    if imp_file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import file not found")
    return imp_file


def serialize_import_job(db: Session, job: ImportJob) -> ImportJobRead:
    imp_file = db.execute(
        select(ImportFile).where(ImportFile.job_id == job.id)
    ).scalar_one_or_none()
    out = ImportJobRead.model_validate(job)
    if imp_file:
        out.original_filename = imp_file.original_filename
        out.file_format = imp_file.file_format
        out.detected_headers = list(imp_file.detected_headers_json or [])
        out.preview_raw_rows = list((imp_file.raw_rows_json or [])[:15])
    return out


def save_mapping_profile(
    db: Session,
    *,
    college_id: str,
    payload: ImportMappingSaveRequest,
    principal: CurrentPrincipal,
) -> ImportMapping:
    valid_targets = {f.key for f in CATEGORY_SPECS[payload.category].fields}
    cleaned = {
        src.strip(): dst.strip()
        for src, dst in payload.column_mapping.items()
        if src.strip() and dst.strip() in valid_targets
    }
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Column mapping must map at least one valid field.",
        )

    if payload.is_default:
        existing_defaults = (
            db.execute(
                select(ImportMapping).where(
                    ImportMapping.college_id == college_id,
                    ImportMapping.category == payload.category,
                    ImportMapping.is_default.is_(True),
                )
            )
            .scalars()
            .all()
        )
        for item in existing_defaults:
            item.is_default = False

    existing = db.execute(
        select(ImportMapping).where(
            ImportMapping.college_id == college_id,
            ImportMapping.category == payload.category,
            ImportMapping.profile_name == payload.profile_name.strip(),
        )
    ).scalar_one_or_none()

    if existing:
        existing.column_mapping_json = cleaned
        existing.is_default = payload.is_default
        mapping_obj = existing
    else:
        mapping_obj = ImportMapping(
            college_id=college_id,
            category=payload.category,
            profile_name=payload.profile_name.strip(),
            column_mapping_json=cleaned,
            is_default=payload.is_default,
            created_by_user_id=principal.user_id,
        )
        db.add(mapping_obj)

    db.flush()
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="imports.mapping.saved",
        resource_type="import_mapping",
        resource_id=mapping_obj.id,
        after_state={"category": payload.category.value, "profile_name": mapping_obj.profile_name},
    )
    db.commit()
    db.refresh(mapping_obj)
    return mapping_obj


def upload_and_parse_file(
    db: Session,
    *,
    college_id: str,
    category: ImportCategory,
    filename: str,
    raw_bytes: bytes,
    content_type: str | None,
    duplicate_strategy: DuplicateStrategy,
    mapping_profile_id: str | None,
    principal: CurrentPrincipal,
) -> ImportJobRead:
    settings = get_settings()
    parsed = parse_upload_bytes(
        filename=filename,
        raw_bytes=raw_bytes,
        max_file_bytes=settings.IMPORT_MAX_FILE_BYTES,
        max_rows=settings.IMPORT_MAX_ROWS,
        max_cols=settings.IMPORT_MAX_COLS,
    )

    saved_map_obj: ImportMapping | None = None
    if mapping_profile_id:
        saved_map_obj = db.get(ImportMapping, mapping_profile_id)
        if saved_map_obj is None or saved_map_obj.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Mapping profile not found"
            )
    else:
        saved_map_obj = db.execute(
            select(ImportMapping).where(
                ImportMapping.college_id == college_id,
                ImportMapping.category == category,
                ImportMapping.is_default.is_(True),
            )
        ).scalar_one_or_none()

    auto_mapped = auto_map_columns(
        category,
        parsed.headers,
        saved_mapping=saved_map_obj.column_mapping_json if saved_map_obj else None,
    )

    job = ImportJob(
        college_id=college_id,
        uploaded_by_user_id=principal.user_id,
        category=category,
        status=ImportJobStatus.PARSED,
        duplicate_strategy=duplicate_strategy,
        selected_mapping_id=saved_map_obj.id if saved_map_obj else None,
        column_mapping_json=auto_mapped,
        total_rows=len(parsed.rows),
    )
    db.add(job)
    db.flush()

    imp_file = ImportFile(
        job_id=job.id,
        college_id=college_id,
        uploaded_by_user_id=principal.user_id,
        original_filename=parsed.original_filename,
        file_format=parsed.file_format,
        content_type=content_type,
        file_size_bytes=parsed.file_size_bytes,
        sha256_checksum=parsed.sha256_checksum,
        row_count=len(parsed.rows),
        column_count=len(parsed.headers),
        detected_headers_json=parsed.headers,
        raw_rows_json=parsed.rows,
    )
    db.add(imp_file)

    now = datetime.now(UTC)
    db.add(
        ImportHistory(
            job_id=job.id,
            college_id=college_id,
            actor_user_id=principal.user_id,
            event_type="JOB_CREATED",
            target_table="import_jobs",
            target_record_id=job.id,
            action="info",
            after_state_json={
                "filename": parsed.original_filename,
                "row_count": len(parsed.rows),
                "category": category.value,
            },
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="imports.file.uploaded",
        resource_type="import_job",
        resource_id=job.id,
        after_state={
            "category": category.value,
            "filename": parsed.original_filename,
            "rows": len(parsed.rows),
        },
    )
    db.commit()
    db.refresh(job)
    return serialize_import_job(db, job)


def _persist_validation(
    db: Session,
    *,
    job: ImportJob,
    imp_file: ImportFile,
    column_mapping: dict[str, str],
    duplicate_strategy: DuplicateStrategy,
    actor_user_id: str,
) -> tuple[list[ValidatedRow], ImportValidationResponse]:
    raw_rows = list(imp_file.raw_rows_json or [])
    validated = validate_import_rows(
        db,
        college_id=job.college_id,
        category=job.category,
        raw_rows=raw_rows,
        column_mapping=column_mapping,
        duplicate_strategy=duplicate_strategy,
    )

    db.execute(delete(ImportError).where(ImportError.job_id == job.id))
    now = datetime.now(UTC)
    error_models: list[ImportError] = []
    create_count = 0
    update_count = 0
    skip_count = 0
    invalid_rows = 0
    preview_items: list[ImportRowPreviewItem] = []

    for row in validated:
        if row.planned_action == "create":
            create_count += 1
            row_status = "valid"
        elif row.planned_action == "update":
            update_count += 1
            row_status = "update"
        elif row.planned_action == "skip":
            skip_count += 1
            row_status = "skip"
        else:
            invalid_rows += 1
            row_status = "invalid"

        for field_name, code, message in row.errors:
            err_model = ImportError(
                job_id=job.id,
                college_id=job.college_id,
                row_number=row.row_number,
                field_name=field_name,
                error_code=code,
                error_message=message,
                raw_row_json=row.raw_row,
                created_at=now,
            )
            db.add(err_model)
            error_models.append(err_model)

        if len(preview_items) < 50:
            preview_items.append(
                ImportRowPreviewItem(
                    row_number=row.row_number,
                    status=row_status,
                    planned_action=row.planned_action,
                    mapped_data=row.mapped_data,
                    errors=[msg for _, _, msg in row.errors],
                )
            )

    db.flush()
    valid_count = create_count + update_count + skip_count
    job.column_mapping_json = column_mapping
    job.duplicate_strategy = duplicate_strategy
    job.status = ImportJobStatus.VALIDATED
    job.total_rows = len(validated)
    job.valid_rows = valid_count
    job.invalid_rows = invalid_rows
    job.summary_json = {
        "planned_create": create_count,
        "planned_update": update_count,
        "planned_skip": skip_count,
        "invalid_rows": invalid_rows,
    }
    db.add(
        ImportHistory(
            job_id=job.id,
            college_id=job.college_id,
            actor_user_id=actor_user_id,
            event_type="VALIDATED",
            target_table="import_jobs",
            target_record_id=job.id,
            action="info",
            after_state_json=job.summary_json,
            created_at=now,
        )
    )
    db.commit()

    response = ImportValidationResponse(
        job_id=job.id,
        status=job.status,
        duplicate_strategy=job.duplicate_strategy,
        total_rows=len(validated),
        valid_rows=valid_count,
        invalid_rows=invalid_rows,
        create_count=create_count,
        update_count=update_count,
        skip_count=skip_count,
        preview_rows=preview_items,
        errors=[ImportErrorRead.model_validate(e) for e in error_models[:200]],
    )
    return validated, response


def apply_mapping_and_validate(
    db: Session,
    *,
    college_id: str,
    job_id: str,
    payload: ImportMappingApplyRequest,
    principal: CurrentPrincipal,
) -> ImportValidationResponse:
    job = _get_job_for_college(db, college_id, job_id)
    if job.status in (ImportJobStatus.COMPLETED, ImportJobStatus.ROLLED_BACK):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot re-validate job in status '{job.status.value}'.",
        )
    imp_file = _get_file_for_job(db, job.id)

    valid_targets = {f.key for f in CATEGORY_SPECS[job.category].fields}
    cleaned_map = {
        src: dst
        for src, dst in payload.column_mapping.items()
        if src in (imp_file.detected_headers_json or []) and dst in valid_targets
    }
    if not cleaned_map:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Column mapping does not map any recognized uploaded header.",
        )

    if payload.save_profile_name:
        saved = save_mapping_profile(
            db,
            college_id=college_id,
            payload=ImportMappingSaveRequest(
                category=job.category,
                profile_name=payload.save_profile_name,
                column_mapping=cleaned_map,
                is_default=payload.set_as_default,
            ),
            principal=principal,
        )
        job.selected_mapping_id = saved.id

    _, validation = _persist_validation(
        db,
        job=job,
        imp_file=imp_file,
        column_mapping=cleaned_map,
        duplicate_strategy=payload.duplicate_strategy,
        actor_user_id=principal.user_id,
    )
    return validation


def _execute_valid_rows(
    db: Session,
    *,
    job: ImportJob,
    validated_rows: list[ValidatedRow],
    actor_user_id: str,
) -> ImportJobRead:
    now = datetime.now(UTC)
    job.status = ImportJobStatus.PROCESSING
    job.started_at = now
    db.flush()

    seed_roles_and_permissions(db)
    faculty_role = db.execute(select(Role).where(Role.name == RoleName.FACULTY.value)).scalar_one()
    student_role = db.execute(select(Role).where(Role.name == RoleName.STUDENT.value)).scalar_one()

    created_count = 0
    updated_count = 0
    skipped_count = 0
    failed_count = sum(1 for r in validated_rows if r.planned_action == "error")

    # Cache / create active timetable versions if importing timetable entries
    tt_versions_cache: dict[tuple[str, str], TimetableVersion] = {
        (v.department_id, v.academic_year_id): v
        for v in db.execute(
            select(TimetableVersion).where(
                TimetableVersion.college_id == job.college_id,
                TimetableVersion.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    }

    try:
        for row in validated_rows:
            if row.planned_action == "error":
                continue
            if row.planned_action == "skip":
                skipped_count += 1
                db.add(
                    ImportHistory(
                        job_id=job.id,
                        college_id=job.college_id,
                        actor_user_id=actor_user_id,
                        event_type="RECORD_SKIPPED",
                        target_table=job.category.value,
                        target_record_id=row.target_id,
                        action="skip",
                        after_state_json=row.mapped_data,
                        created_at=now,
                    )
                )
                continue

            data = row.mapped_data

            if job.category == ImportCategory.DEPARTMENTS:
                if row.planned_action == "create":
                    dept = Department(
                        college_id=job.college_id,
                        code=data["code"],
                        name=data["name"],
                        is_active=data["is_active"],
                    )
                    db.add(dept)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="departments",
                            target_record_id=dept.id,
                            action="create",
                            after_state_json={
                                "code": dept.code,
                                "name": dept.name,
                                "is_active": dept.is_active,
                            },
                            created_at=now,
                        )
                    )
                else:
                    dept = db.get(Department, row.target_id)
                    assert dept is not None
                    before = {"code": dept.code, "name": dept.name, "is_active": dept.is_active}
                    dept.name = data["name"]
                    dept.is_active = data["is_active"]
                    after = {"code": dept.code, "name": dept.name, "is_active": dept.is_active}
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="departments",
                            target_record_id=dept.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

            elif job.category == ImportCategory.CLASSROOMS:
                if row.planned_action == "create":
                    room = Classroom(
                        college_id=job.college_id,
                        department_id=data["department_id"],
                        building=data["building"],
                        floor=data["floor"],
                        room_number=data["room_number"],
                        capacity=data["capacity"],
                        is_lab=data["is_lab"],
                    )
                    db.add(room)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="classrooms",
                            target_record_id=room.id,
                            action="create",
                            after_state_json={
                                "department_id": room.department_id,
                                "building": room.building,
                                "floor": room.floor,
                                "room_number": room.room_number,
                                "capacity": room.capacity,
                                "is_lab": room.is_lab,
                            },
                            created_at=now,
                        )
                    )
                else:
                    room = db.get(Classroom, row.target_id)
                    assert room is not None
                    before = {
                        "department_id": room.department_id,
                        "floor": room.floor,
                        "capacity": room.capacity,
                        "is_lab": room.is_lab,
                    }
                    room.department_id = data["department_id"]
                    room.floor = data["floor"]
                    room.capacity = data["capacity"]
                    room.is_lab = data["is_lab"]
                    after = {
                        "department_id": room.department_id,
                        "floor": room.floor,
                        "capacity": room.capacity,
                        "is_lab": room.is_lab,
                    }
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="classrooms",
                            target_record_id=room.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

            elif job.category == ImportCategory.SUBJECTS:
                if row.planned_action == "create":
                    sub = Subject(
                        college_id=job.college_id,
                        department_id=data["department_id"],
                        code=data["code"],
                        name=data["name"],
                        credits=data["credits"],
                        ecap_subject_code=data["ecap_subject_code"],
                    )
                    db.add(sub)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="subjects",
                            target_record_id=sub.id,
                            action="create",
                            after_state_json={
                                "code": sub.code,
                                "name": sub.name,
                                "credits": sub.credits,
                            },
                            created_at=now,
                        )
                    )
                else:
                    sub = db.get(Subject, row.target_id)
                    assert sub is not None
                    before = {
                        "name": sub.name,
                        "credits": sub.credits,
                        "ecap_subject_code": sub.ecap_subject_code,
                    }
                    sub.name = data["name"]
                    sub.credits = data["credits"]
                    sub.ecap_subject_code = data["ecap_subject_code"]
                    after = {
                        "name": sub.name,
                        "credits": sub.credits,
                        "ecap_subject_code": sub.ecap_subject_code,
                    }
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="subjects",
                            target_record_id=sub.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

            elif job.category == ImportCategory.FACULTY:
                if row.planned_action == "create":
                    user = User(
                        email=data["email"],
                        full_name=data["full_name"],
                        password_hash=hash_password(secrets.token_urlsafe(18)),
                        college_id=job.college_id,
                        department_id=data["department_id"],
                        is_active=True,
                    )
                    db.add(user)
                    db.flush()
                    db.add(UserRole(user_id=user.id, role_id=faculty_role.id))
                    fac = Faculty(
                        college_id=job.college_id,
                        user_id=user.id,
                        department_id=data["department_id"],
                        employee_code=data["employee_code"],
                        designation=data["designation"],
                        ecap_faculty_id=data["ecap_faculty_id"],
                    )
                    db.add(fac)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="faculty",
                            target_record_id=fac.id,
                            action="create",
                            after_state_json={
                                "employee_code": fac.employee_code,
                                "user_id": user.id,
                                "department_id": fac.department_id,
                            },
                            created_at=now,
                        )
                    )
                else:
                    fac = db.get(Faculty, row.target_id)
                    assert fac is not None
                    user = db.get(User, fac.user_id)
                    assert user is not None
                    before = {
                        "department_id": fac.department_id,
                        "designation": fac.designation,
                        "ecap_faculty_id": fac.ecap_faculty_id,
                        "full_name": user.full_name,
                        "email": user.email,
                    }
                    fac.department_id = data["department_id"]
                    fac.designation = data["designation"]
                    fac.ecap_faculty_id = data["ecap_faculty_id"]
                    user.department_id = data["department_id"]
                    user.full_name = data["full_name"]
                    user.email = data["email"]
                    after = {
                        "department_id": fac.department_id,
                        "designation": fac.designation,
                        "ecap_faculty_id": fac.ecap_faculty_id,
                        "full_name": user.full_name,
                        "email": user.email,
                    }
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="faculty",
                            target_record_id=fac.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

            elif job.category == ImportCategory.STUDENTS:
                if row.planned_action == "create":
                    user = User(
                        email=data["email"],
                        full_name=data["full_name"],
                        password_hash=hash_password(secrets.token_urlsafe(18)),
                        college_id=job.college_id,
                        department_id=data["department_id"],
                        is_active=True,
                    )
                    db.add(user)
                    db.flush()
                    db.add(UserRole(user_id=user.id, role_id=student_role.id))
                    stu = Student(
                        college_id=job.college_id,
                        user_id=user.id,
                        department_id=data["department_id"],
                        section_id=data["section_id"],
                        roll_number=data["roll_number"],
                        ecap_student_id=data["ecap_student_id"],
                        alternative_verification_required=data["alternative_verification_required"],
                    )
                    db.add(stu)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="students",
                            target_record_id=stu.id,
                            action="create",
                            after_state_json={
                                "roll_number": stu.roll_number,
                                "user_id": user.id,
                                "section_id": stu.section_id,
                            },
                            created_at=now,
                        )
                    )
                else:
                    stu = db.get(Student, row.target_id)
                    assert stu is not None
                    user = db.get(User, stu.user_id)
                    assert user is not None
                    before = {
                        "department_id": stu.department_id,
                        "section_id": stu.section_id,
                        "ecap_student_id": stu.ecap_student_id,
                        "alternative_verification_required": stu.alternative_verification_required,
                        "full_name": user.full_name,
                        "email": user.email,
                    }
                    stu.department_id = data["department_id"]
                    stu.section_id = data["section_id"]
                    stu.ecap_student_id = data["ecap_student_id"]
                    stu.alternative_verification_required = data[
                        "alternative_verification_required"
                    ]
                    user.department_id = data["department_id"]
                    user.full_name = data["full_name"]
                    user.email = data["email"]
                    after = {
                        "department_id": stu.department_id,
                        "section_id": stu.section_id,
                        "ecap_student_id": stu.ecap_student_id,
                        "alternative_verification_required": stu.alternative_verification_required,
                        "full_name": user.full_name,
                        "email": user.email,
                    }
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="students",
                            target_record_id=stu.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

            elif job.category == ImportCategory.TIMETABLE:
                ver_key = (data["department_id"], data["academic_year_id"])
                tt_ver = tt_versions_cache.get(ver_key)
                if tt_ver is None:
                    tt_ver = TimetableVersion(
                        college_id=job.college_id,
                        department_id=data["department_id"],
                        academic_year_id=data["academic_year_id"],
                        version_number=1,
                        effective_from=date.today(),
                        is_active=True,
                        created_by_user_id=actor_user_id,
                    )
                    db.add(tt_ver)
                    db.flush()
                    tt_versions_cache[ver_key] = tt_ver

                if row.planned_action == "create":
                    entry = TimetableEntry(
                        college_id=job.college_id,
                        timetable_version_id=tt_ver.id,
                        day_of_week=data["day_of_week"],
                        period_id=data["period_id"],
                        section_id=data["section_id"],
                        subject_id=data["subject_id"],
                        faculty_id=data["faculty_id"],
                        classroom_id=data["classroom_id"],
                        is_cancelled=False,
                    )
                    db.add(entry)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="timetable",
                            target_record_id=entry.id,
                            action="create",
                            after_state_json={
                                "timetable_version_id": entry.timetable_version_id,
                                "day_of_week": entry.day_of_week,
                                "period_id": entry.period_id,
                                "section_id": entry.section_id,
                                "faculty_id": entry.faculty_id,
                                "classroom_id": entry.classroom_id,
                            },
                            created_at=now,
                        )
                    )
                else:
                    entry = db.get(TimetableEntry, row.target_id)
                    assert entry is not None
                    before = {
                        "subject_id": entry.subject_id,
                        "faculty_id": entry.faculty_id,
                        "classroom_id": entry.classroom_id,
                    }
                    entry.subject_id = data["subject_id"]
                    entry.faculty_id = data["faculty_id"]
                    entry.classroom_id = data["classroom_id"]
                    after = {
                        "subject_id": entry.subject_id,
                        "faculty_id": entry.faculty_id,
                        "classroom_id": entry.classroom_id,
                    }
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="timetable",
                            target_record_id=entry.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

            elif job.category == ImportCategory.NVR_DVRS:
                enc_cfg = (
                    encrypt_device_secret_payload({"host": data["host"], "port": data["port"]})
                    if data.get("host")
                    else None
                )
                if row.planned_action == "create":
                    nvr = NvrDvrDevice(
                        college_id=job.college_id,
                        network_device_id=data["network_device_id"],
                        code=data["code"],
                        name=data["name"],
                        manufacturer=CameraManufacturer(data["manufacturer"]),
                        channel_count=data["channel_count"],
                        encrypted_connection_config=enc_cfg or None,
                        status=DeviceStatus.ONLINE if enc_cfg else DeviceStatus.UNCONFIGURED,
                    )
                    db.add(nvr)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="nvr_dvrs",
                            target_record_id=nvr.id,
                            action="create",
                            after_state_json={"code": nvr.code, "name": nvr.name},
                            created_at=now,
                        )
                    )
                else:
                    nvr = db.get(NvrDvrDevice, row.target_id)
                    assert nvr is not None
                    before = {
                        "name": nvr.name,
                        "manufacturer": nvr.manufacturer.value,
                        "channel_count": nvr.channel_count,
                        "network_device_id": nvr.network_device_id,
                    }
                    nvr.name = data["name"]
                    nvr.manufacturer = CameraManufacturer(data["manufacturer"])
                    nvr.channel_count = data["channel_count"]
                    nvr.network_device_id = data["network_device_id"]
                    if enc_cfg:
                        nvr.encrypted_connection_config = enc_cfg
                    after = {
                        "name": nvr.name,
                        "manufacturer": nvr.manufacturer.value,
                        "channel_count": nvr.channel_count,
                        "network_device_id": nvr.network_device_id,
                    }
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="nvr_dvrs",
                            target_record_id=nvr.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

            elif job.category == ImportCategory.CAMERAS:
                if row.planned_action == "create":
                    cam = Camera(
                        college_id=job.college_id,
                        department_id=data["department_id"],
                        classroom_id=data["classroom_id"],
                        nvr_dvr_id=data["nvr_dvr_id"],
                        camera_code=data["camera_code"],
                        name=data["name"],
                        manufacturer=CameraManufacturer(data["manufacturer"]),
                        protocol=StreamProtocol(data["protocol"]),
                        onvif_profile=data["onvif_profile"],
                        nvr_channel_number=data["nvr_channel_number"],
                        supports_onvif=data["protocol"] == StreamProtocol.ONVIF_RTSP.value,
                        sample_interval_sec=data["sample_interval_sec"],
                        status=DeviceStatus.UNCONFIGURED,
                    )
                    db.add(cam)
                    db.flush()
                    created_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_CREATED",
                            target_table="cameras",
                            target_record_id=cam.id,
                            action="create",
                            after_state_json={"camera_code": cam.camera_code, "name": cam.name},
                            created_at=now,
                        )
                    )
                else:
                    cam = db.get(Camera, row.target_id)
                    assert cam is not None
                    before = {
                        "name": cam.name,
                        "department_id": cam.department_id,
                        "classroom_id": cam.classroom_id,
                        "nvr_dvr_id": cam.nvr_dvr_id,
                        "nvr_channel_number": cam.nvr_channel_number,
                        "manufacturer": cam.manufacturer.value,
                        "protocol": cam.protocol.value,
                        "sample_interval_sec": cam.sample_interval_sec,
                    }
                    cam.name = data["name"]
                    cam.department_id = data["department_id"]
                    cam.classroom_id = data["classroom_id"]
                    cam.nvr_dvr_id = data["nvr_dvr_id"]
                    cam.nvr_channel_number = data["nvr_channel_number"]
                    cam.manufacturer = CameraManufacturer(data["manufacturer"])
                    cam.protocol = StreamProtocol(data["protocol"])
                    cam.sample_interval_sec = data["sample_interval_sec"]
                    cam.onvif_profile = data["onvif_profile"]
                    after = {
                        "name": cam.name,
                        "department_id": cam.department_id,
                        "classroom_id": cam.classroom_id,
                        "nvr_dvr_id": cam.nvr_dvr_id,
                        "nvr_channel_number": cam.nvr_channel_number,
                        "manufacturer": cam.manufacturer.value,
                        "protocol": cam.protocol.value,
                        "sample_interval_sec": cam.sample_interval_sec,
                    }
                    updated_count += 1
                    db.add(
                        ImportHistory(
                            job_id=job.id,
                            college_id=job.college_id,
                            actor_user_id=actor_user_id,
                            event_type="RECORD_UPDATED",
                            target_table="cameras",
                            target_record_id=cam.id,
                            action="update",
                            before_state_json=before,
                            after_state_json=after,
                            created_at=now,
                        )
                    )

        done_at = datetime.now(UTC)
        job.created_count = created_count
        job.updated_count = updated_count
        job.skipped_count = skipped_count
        job.failed_count = failed_count
        job.status = ImportJobStatus.COMPLETED
        job.completed_at = done_at
        job.rollback_available = (created_count + updated_count) > 0
        job.summary_json = {
            "created": created_count,
            "updated": updated_count,
            "skipped": skipped_count,
            "failed_invalid": failed_count,
        }
        db.add(
            ImportHistory(
                job_id=job.id,
                college_id=job.college_id,
                actor_user_id=actor_user_id,
                event_type="IMPORT_CONFIRMED",
                target_table="import_jobs",
                target_record_id=job.id,
                action="info",
                after_state_json=job.summary_json,
                created_at=done_at,
            )
        )
        record_audit_log(
            db,
            actor_user_id=actor_user_id,
            college_id=job.college_id,
            action="imports.job.completed",
            resource_type="import_job",
            resource_id=job.id,
            after_state=job.summary_json,
        )
        db.commit()
        db.refresh(job)
        return serialize_import_job(db, job)

    except IntegrityError as exc:
        db.rollback()
        job = _get_job_for_college(db, job.college_id, job.id)
        job.status = ImportJobStatus.FAILED
        job.completed_at = datetime.now(UTC)
        job.summary_json = {"error": f"Database constraint rejected transaction: {exc}"}
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Import transaction rolled back due to a database constraint conflict.",
        ) from exc


def _run_background_import(
    session_factory: sessionmaker,
    *,
    college_id: str,
    job_id: str,
    duplicate_strategy: DuplicateStrategy,
    actor_user_id: str,
) -> None:
    with session_factory() as bg_db:
        job = _get_job_for_college(bg_db, college_id, job_id)
        imp_file = _get_file_for_job(bg_db, job.id)
        validated = validate_import_rows(
            bg_db,
            college_id=college_id,
            category=job.category,
            raw_rows=list(imp_file.raw_rows_json or []),
            column_mapping=dict(job.column_mapping_json or {}),
            duplicate_strategy=duplicate_strategy,
        )
        _execute_valid_rows(
            bg_db,
            job=job,
            validated_rows=validated,
            actor_user_id=actor_user_id,
        )


def confirm_and_execute_import(
    db: Session,
    *,
    college_id: str,
    job_id: str,
    payload: ImportConfirmRequest,
    principal: CurrentPrincipal,
    background_tasks: BackgroundTasks | None = None,
) -> ImportJobRead:
    if not payload.confirm_import:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm_import=true) is required.",
        )

    job = _get_job_for_college(db, college_id, job_id)
    if job.status in (
        ImportJobStatus.COMPLETED,
        ImportJobStatus.PROCESSING,
        ImportJobStatus.ROLLED_BACK,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Import job cannot be executed from status '{job.status.value}'.",
        )
    if not job.column_mapping_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Column mapping must be configured before confirmation.",
        )

    imp_file = _get_file_for_job(db, job.id)
    strategy = payload.duplicate_strategy or job.duplicate_strategy
    validated, _ = _persist_validation(
        db,
        job=job,
        imp_file=imp_file,
        column_mapping=dict(job.column_mapping_json),
        duplicate_strategy=strategy,
        actor_user_id=principal.user_id,
    )

    settings = get_settings()
    if background_tasks is not None and len(validated) > settings.IMPORT_BACKGROUND_THRESHOLD:
        job.status = ImportJobStatus.PROCESSING
        job.started_at = datetime.now(UTC)
        db.commit()
        db.refresh(job)
        bound_session_factory = sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind())
        background_tasks.add_task(
            _run_background_import,
            bound_session_factory,
            college_id=college_id,
            job_id=job.id,
            duplicate_strategy=strategy,
            actor_user_id=principal.user_id,
        )
        return serialize_import_job(db, job)

    return _execute_valid_rows(
        db,
        job=job,
        validated_rows=validated,
        actor_user_id=principal.user_id,
    )


def _check_safe_to_delete(
    db: Session,
    *,
    table: str,
    record_id: str,
    same_job_deleted_ids: set[tuple[str, str]],
) -> None:
    if table == "departments":
        has_fac = (
            db.execute(select(Faculty.id).where(Faculty.department_id == record_id)).scalars().all()
        )
        if any(("faculty", fid) not in same_job_deleted_ids for fid in has_fac):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback department: dependent faculty records exist.",
            )
        has_sub = (
            db.execute(select(Subject.id).where(Subject.department_id == record_id)).scalars().all()
        )
        if any(("subjects", sid) not in same_job_deleted_ids for sid in has_sub):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback department: dependent subjects exist.",
            )
        has_room = (
            db.execute(select(Classroom.id).where(Classroom.department_id == record_id))
            .scalars()
            .all()
        )
        if any(("classrooms", cid) not in same_job_deleted_ids for cid in has_room):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback department: dependent classrooms exist.",
            )
        if db.execute(select(Section.id).where(Section.department_id == record_id)).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback department: dependent sections exist.",
            )
    elif table == "classrooms":
        if db.execute(
            select(TimetableEntry.id).where(TimetableEntry.classroom_id == record_id)
        ).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback classroom: timetable entries reference this room.",
            )
        if db.execute(select(Camera.id).where(Camera.classroom_id == record_id)).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback classroom: cameras are mapped to this room.",
            )
    elif table == "subjects":
        if db.execute(
            select(TimetableEntry.id).where(TimetableEntry.subject_id == record_id)
        ).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback subject: timetable entries reference this subject.",
            )
    elif table == "faculty":
        if db.execute(
            select(TimetableEntry.id).where(TimetableEntry.faculty_id == record_id)
        ).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback faculty: timetable entries reference this faculty member.",
            )
        if db.execute(
            select(AttendanceSession.id).where(AttendanceSession.assigned_faculty_id == record_id)
        ).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback faculty: attendance sessions reference this faculty.",
            )
    elif table == "students":
        if db.execute(
            select(AttendanceRecord.id).where(AttendanceRecord.student_id == record_id)
        ).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback student: attendance records exist for this student.",
            )
    elif table == "timetable":
        if db.execute(
            select(AttendanceSession.id).where(AttendanceSession.timetable_entry_id == record_id)
        ).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback timetable entry: attendance sessions reference it.",
            )
    elif table == "nvr_dvrs":
        if db.execute(select(Camera.id).where(Camera.nvr_dvr_id == record_id)).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rollback NVR/DVR: registered cameras still reference it.",
            )


def rollback_import_job(
    db: Session,
    *,
    college_id: str,
    job_id: str,
    principal: CurrentPrincipal,
) -> ImportRollbackResponse:
    job = _get_job_for_college(db, college_id, job_id)
    if job.status == ImportJobStatus.ROLLED_BACK:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Import job has already been rolled back."
        )
    if job.status != ImportJobStatus.COMPLETED or not job.rollback_available:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rollback is not available for this import job.",
        )

    mutations = (
        db.execute(
            select(ImportHistory)
            .where(
                ImportHistory.job_id == job.id,
                ImportHistory.action.in_(["create", "update"]),
                ImportHistory.rolled_back.is_(False),
            )
            .order_by(ImportHistory.created_at.desc(), ImportHistory.id.desc())
        )
        .scalars()
        .all()
    )

    same_job_deleted_ids = {
        (m.target_table, m.target_record_id)
        for m in mutations
        if m.action == "create" and m.target_table and m.target_record_id
    }

    reverted_created = 0
    restored_updated = 0

    table_model_map = {
        "departments": Department,
        "classrooms": Classroom,
        "subjects": Subject,
        "faculty": Faculty,
        "students": Student,
        "timetable": TimetableEntry,
        "nvr_dvrs": NvrDvrDevice,
        "cameras": Camera,
    }

    try:
        for item in mutations:
            if not item.target_table or not item.target_record_id:
                continue
            model_cls = table_model_map.get(item.target_table)
            if model_cls is None:
                continue
            obj = db.get(model_cls, item.target_record_id)
            if obj is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Cannot rollback: {item.target_table} '{item.target_record_id}' "
                        "no longer exists."
                    ),
                )

            if item.action == "create":
                _check_safe_to_delete(
                    db,
                    table=item.target_table,
                    record_id=item.target_record_id,
                    same_job_deleted_ids=same_job_deleted_ids,
                )
                linked_user_id = (item.after_state_json or {}).get("user_id")
                db.delete(obj)
                db.flush()
                if linked_user_id and item.target_table in ("faculty", "students"):
                    linked_user = db.get(User, linked_user_id)
                    if linked_user is not None:
                        db.delete(linked_user)
                        db.flush()
                item.rolled_back = True
                reverted_created += 1

            elif item.action == "update":
                before = dict(item.before_state_json or {})
                after = dict(item.after_state_json or {})
                # Verify record wasn't modified externally since import
                for key, expected_val in after.items():
                    if key in ("user_id",) or not hasattr(obj, key):
                        continue
                    curr_val = getattr(obj, key)
                    curr_cmp = curr_val.value if hasattr(curr_val, "value") else curr_val
                    if curr_cmp != expected_val:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=(
                                f"Cannot safely rollback {item.target_table} "
                                f"'{item.target_record_id}': '{key}' changed after import."
                            ),
                        )

                for key, orig_val in before.items():
                    if key == "manufacturer" and hasattr(obj, "manufacturer"):
                        obj.manufacturer = CameraManufacturer(orig_val)
                    elif key == "protocol" and hasattr(obj, "protocol"):
                        obj.protocol = StreamProtocol(orig_val)
                    elif hasattr(obj, key):
                        setattr(obj, key, orig_val)

                if item.target_table in ("faculty", "students") and hasattr(obj, "user_id"):
                    linked_user = db.get(User, obj.user_id)
                    if linked_user is not None:
                        if "full_name" in before:
                            linked_user.full_name = before["full_name"]
                        if "email" in before:
                            linked_user.email = before["email"]
                        if "department_id" in before:
                            linked_user.department_id = before["department_id"]

                db.flush()
                item.rolled_back = True
                restored_updated += 1

        now = datetime.now(UTC)
        job.status = ImportJobStatus.ROLLED_BACK
        job.rollback_available = False
        job.rolled_back_at = now
        job.rolled_back_by_user_id = principal.user_id
        db.add(
            ImportHistory(
                job_id=job.id,
                college_id=college_id,
                actor_user_id=principal.user_id,
                event_type="IMPORT_ROLLED_BACK",
                target_table="import_jobs",
                target_record_id=job.id,
                action="info",
                after_state_json={
                    "reverted_created": reverted_created,
                    "restored_updated": restored_updated,
                },
                created_at=now,
            )
        )
        record_audit_log(
            db,
            actor_user_id=principal.user_id,
            college_id=college_id,
            action="imports.job.rolled_back",
            resource_type="import_job",
            resource_id=job.id,
            after_state={
                "reverted_created": reverted_created,
                "restored_updated": restored_updated,
            },
        )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rollback blocked by downstream foreign key dependencies.",
        ) from exc

    return ImportRollbackResponse(
        job_id=job.id,
        status=job.status,
        reverted_created=reverted_created,
        restored_updated=restored_updated,
        message=f"Rolled back {reverted_created} created and {restored_updated} updated records.",
    )


def export_college_data(
    db: Session,
    *,
    college_id: str,
    category: ImportCategory,
    file_format: str,
    principal: CurrentPrincipal,
) -> tuple[bytes, str, str]:
    depts = {
        d.id: d
        for d in db.execute(select(Department).where(Department.college_id == college_id)).scalars()
    }
    ays = {
        a.id: a
        for a in db.execute(
            select(AcademicYear).where(AcademicYear.college_id == college_id)
        ).scalars()
    }
    rows: list[dict[str, Any]] = []

    if category == ImportCategory.DEPARTMENTS:
        for d in depts.values():
            rows.append({"code": d.code, "name": d.name, "is_active": d.is_active})
    elif category == ImportCategory.FACULTY:
        q = (
            select(Faculty, User)
            .join(User, User.id == Faculty.user_id)
            .where(Faculty.college_id == college_id)
        )
        for fac, usr in db.execute(q).all():
            rows.append(
                {
                    "employee_code": fac.employee_code,
                    "full_name": usr.full_name,
                    "email": usr.email,
                    "department_code": depts[fac.department_id].code
                    if fac.department_id in depts
                    else "",
                    "designation": fac.designation,
                    "ecap_faculty_id": fac.ecap_faculty_id or "",
                }
            )
    elif category == ImportCategory.STUDENTS:
        secs = {
            s.id: s
            for s in db.execute(select(Section).where(Section.college_id == college_id)).scalars()
        }
        q = (
            select(Student, User)
            .join(User, User.id == Student.user_id)
            .where(Student.college_id == college_id)
        )
        for stu, usr in db.execute(q).all():
            sec = secs.get(stu.section_id)
            ay = ays.get(sec.academic_year_id) if sec else None
            rows.append(
                {
                    "roll_number": stu.roll_number,
                    "full_name": usr.full_name,
                    "email": usr.email,
                    "department_code": depts[stu.department_id].code
                    if stu.department_id in depts
                    else "",
                    "academic_year_code": ay.code if ay else "",
                    "section_code": sec.code if sec else "",
                    "ecap_student_id": stu.ecap_student_id or "",
                    "alternative_verification_required": stu.alternative_verification_required,
                }
            )
    elif category == ImportCategory.CLASSROOMS:
        for c in db.execute(select(Classroom).where(Classroom.college_id == college_id)).scalars():
            rows.append(
                {
                    "department_code": depts[c.department_id].code
                    if c.department_id in depts
                    else "",
                    "building": c.building,
                    "floor": c.floor,
                    "room_number": c.room_number,
                    "capacity": c.capacity,
                    "is_lab": c.is_lab,
                }
            )
    elif category == ImportCategory.SUBJECTS:
        for s in db.execute(select(Subject).where(Subject.college_id == college_id)).scalars():
            rows.append(
                {
                    "department_code": depts[s.department_id].code
                    if s.department_id in depts
                    else "",
                    "code": s.code,
                    "name": s.name,
                    "credits": s.credits,
                    "ecap_subject_code": s.ecap_subject_code or "",
                }
            )
    elif category == ImportCategory.TIMETABLE:
        versions = {
            v.id: v
            for v in db.execute(
                select(TimetableVersion).where(TimetableVersion.college_id == college_id)
            ).scalars()
        }
        periods = {
            p.id: p
            for p in db.execute(select(Period).where(Period.college_id == college_id)).scalars()
        }
        secs = {
            s.id: s
            for s in db.execute(select(Section).where(Section.college_id == college_id)).scalars()
        }
        subs = {
            s.id: s
            for s in db.execute(select(Subject).where(Subject.college_id == college_id)).scalars()
        }
        facs = {
            f.id: f
            for f in db.execute(select(Faculty).where(Faculty.college_id == college_id)).scalars()
        }
        rooms = {
            r.id: r
            for r in db.execute(
                select(Classroom).where(Classroom.college_id == college_id)
            ).scalars()
        }
        for e in db.execute(
            select(TimetableEntry).where(TimetableEntry.college_id == college_id)
        ).scalars():
            ver = versions.get(e.timetable_version_id)
            dept = depts.get(ver.department_id) if ver else None
            ay = ays.get(ver.academic_year_id) if ver else None
            p = periods.get(e.period_id)
            sec = secs.get(e.section_id)
            sub = subs.get(e.subject_id)
            fac = facs.get(e.faculty_id)
            rm = rooms.get(e.classroom_id)
            rows.append(
                {
                    "department_code": dept.code if dept else "",
                    "academic_year_code": ay.code if ay else "",
                    "day_of_week": e.day_of_week,
                    "period_number": p.period_number if p else "",
                    "section_code": sec.code if sec else "",
                    "subject_code": sub.code if sub else "",
                    "employee_code": fac.employee_code if fac else "",
                    "building": rm.building if rm else "",
                    "room_number": rm.room_number if rm else "",
                }
            )
    elif category == ImportCategory.NVR_DVRS:
        for n in db.execute(
            select(NvrDvrDevice).where(NvrDvrDevice.college_id == college_id)
        ).scalars():
            rows.append(
                {
                    "code": n.code,
                    "name": n.name,
                    "manufacturer": n.manufacturer.value,
                    "channel_count": n.channel_count,
                    "status": n.status.value,
                }
            )
    elif category == ImportCategory.CAMERAS:
        rooms = {
            r.id: r
            for r in db.execute(
                select(Classroom).where(Classroom.college_id == college_id)
            ).scalars()
        }
        nvrs = {
            n.id: n
            for n in db.execute(
                select(NvrDvrDevice).where(NvrDvrDevice.college_id == college_id)
            ).scalars()
        }
        for c in db.execute(select(Camera).where(Camera.college_id == college_id)).scalars():
            rm = rooms.get(c.classroom_id)
            nvr = nvrs.get(c.nvr_dvr_id) if c.nvr_dvr_id else None
            rows.append(
                {
                    "camera_code": c.camera_code,
                    "name": c.name,
                    "department_code": depts[c.department_id].code
                    if c.department_id in depts
                    else "",
                    "building": rm.building if rm else "",
                    "room_number": rm.room_number if rm else "",
                    "manufacturer": c.manufacturer.value,
                    "protocol": c.protocol.value,
                    "nvr_code": nvr.code if nvr else "",
                    "nvr_channel_number": c.nvr_channel_number or "",
                    "sample_interval_sec": c.sample_interval_sec,
                }
            )

    columns = [f.key for f in CATEGORY_SPECS[category].fields if f.key != "host"]
    sanitized_rows = [{k: sanitize_export_cell(r.get(k, "")) for k in columns} for r in rows]
    df = pd.DataFrame(sanitized_rows, columns=columns)

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="imports.data.exported",
        resource_type=category.value,
        resource_id=college_id,
        after_state={"category": category.value, "row_count": len(rows), "format": file_format},
    )
    db.commit()

    fmt = file_format.lower().lstrip(".")
    if fmt == "xlsx":
        buf = BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name=category.value[:31])
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"smartattend_{category.value}_export.xlsx",
        )
    if fmt == "csv":
        return (
            df.to_csv(index=False).encode("utf-8"),
            "text/csv; charset=utf-8",
            f"smartattend_{category.value}_export.csv",
        )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported export format. Use 'csv' or 'xlsx'.",
    )
