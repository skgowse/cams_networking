from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.service import (
    enroll_face_template,
    enroll_student_from_photo,
    ensure_default_model_version,
    process_period_attendance_with_ai,
    register_model_version,
    run_benchmark_evaluation,
    update_biometric_consent,
)
from app.ai.video_test import analyze_uploaded_cctv_video
from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    require_roles,
)
from app.db.session import get_db
from app.models.academic import Student
from app.models.attendance import ModelVersion
from app.schemas.ai import (
    BiometricConsentRead,
    BiometricConsentUpdateRequest,
    EvaluationScenarioRequest,
    FaceTemplateEnrollRequest,
    FaceTemplateRead,
    GeneratedAttendanceSessionRead,
    ModelVersionCreate,
    ModelVersionRead,
    ProcessPeriodAttendanceRequest,
    VideoTestResultRead,
)

router = APIRouter(prefix="/ai", tags=["AI Processing & Biometric Governance"])


@router.get("/model-versions", response_model=list[ModelVersionRead])
def list_model_versions(
    _: Annotated[
        CurrentPrincipal,
        Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.HOD)),
    ],
    db: Session = Depends(get_db),
) -> list[ModelVersion]:
    ensure_default_model_version(db)
    return list(
        db.execute(select(ModelVersion).order_by(ModelVersion.created_at.desc())).scalars().all()
    )


@router.post(
    "/model-versions",
    response_model=ModelVersionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_model_version(
    payload: ModelVersionCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN))],
    db: Session = Depends(get_db),
) -> ModelVersion:
    return register_model_version(db, payload=payload, actor_user_id=principal.user_id)


@router.post(
    "/colleges/{college_id}/students/{student_id}/consent",
    response_model=BiometricConsentRead,
)
def set_student_biometric_consent(
    college_id: str,
    student_id: str,
    payload: BiometricConsentUpdateRequest,
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.HOD)),
    ],
    db: Session = Depends(get_db),
) -> BiometricConsentRead:
    enforce_college_scope(principal, college_id)
    student = db.get(Student, student_id)
    if student is None or student.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    consent = update_biometric_consent(
        db,
        student=student,
        consent_version=payload.consent_version,
        consent_status=payload.status,
        actor_user_id=principal.user_id,
    )
    return BiometricConsentRead.model_validate(consent)


@router.post(
    "/colleges/{college_id}/students/{student_id}/templates",
    response_model=FaceTemplateRead,
    status_code=status.HTTP_201_CREATED,
)
def enroll_student_face_template(
    college_id: str,
    student_id: str,
    payload: FaceTemplateEnrollRequest,
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN)),
    ],
    db: Session = Depends(get_db),
) -> FaceTemplateRead:
    enforce_college_scope(principal, college_id)
    student = db.get(Student, student_id)
    if student is None or student.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    tpl = enroll_face_template(
        db, student=student, payload=payload, actor_user_id=principal.user_id
    )
    return FaceTemplateRead.model_validate(tpl)


@router.post(
    "/colleges/{college_id}/students/{student_id}/enroll-photo",
    response_model=FaceTemplateRead,
    status_code=status.HTTP_201_CREATED,
)
async def enroll_student_face_from_photo(
    college_id: str,
    student_id: str,
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN)),
    ],
    file: Annotated[UploadFile, File(...)],
    db: Session = Depends(get_db),
    model_version_id: Annotated[str | None, Form()] = None,
) -> FaceTemplateRead:
    enforce_college_scope(principal, college_id)
    student = db.get(Student, student_id)
    if student is None or student.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    raw_bytes = await file.read()
    tpl = enroll_student_from_photo(
        db,
        student=student,
        raw_bytes=raw_bytes,
        actor_user_id=principal.user_id,
        model_version_id=model_version_id or None,
    )
    return FaceTemplateRead.model_validate(tpl)


@router.post(
    "/colleges/{college_id}/process-period",
    response_model=GeneratedAttendanceSessionRead,
)
def process_period_attendance(
    college_id: str,
    payload: ProcessPeriodAttendanceRequest,
    principal: Annotated[
        CurrentPrincipal,
        Depends(
            require_roles(
                RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.HOD, RoleName.FACULTY
            )
        ),
    ],
    db: Session = Depends(get_db),
) -> GeneratedAttendanceSessionRead:
    enforce_college_scope(principal, college_id)
    return process_period_attendance_with_ai(
        db, college_id=college_id, payload=payload, actor_user_id=principal.user_id
    )


@router.post("/evaluate")
def evaluate_ai_pipeline(
    payload: EvaluationScenarioRequest,
    _: Annotated[
        CurrentPrincipal,
        Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN)),
    ],
) -> dict:
    return run_benchmark_evaluation(payload)


@router.post("/colleges/{college_id}/test-video", response_model=VideoTestResultRead)
async def test_cctv_video_upload(
    college_id: str,
    principal: Annotated[
        CurrentPrincipal,
        Depends(
            require_roles(
                RoleName.SUPER_ADMIN,
                RoleName.COLLEGE_ADMIN,
                RoleName.HOD,
                RoleName.FACULTY,
                RoleName.NETWORK_ENGINEER,
            )
        ),
    ],
    file: Annotated[UploadFile, File(...)],
    db: Session = Depends(get_db),
    sample_count: Annotated[int, Form(ge=1, le=20)] = 5,
    dry_run: Annotated[bool, Form()] = True,
    camera_id: Annotated[str | None, Form()] = None,
    timetable_entry_id: Annotated[str | None, Form()] = None,
    session_date: Annotated[date | None, Form()] = None,
    tile_grid: Annotated[str, Form()] = "2x2",
    roi_top_pct: Annotated[float, Form(ge=0.0, le=0.8)] = 0.28,
    roi_bottom_pct: Annotated[float, Form(ge=0.2, le=1.0)] = 1.0,
    roi_left_pct: Annotated[float, Form(ge=0.0, le=0.8)] = 0.0,
    roi_right_pct: Annotated[float, Form(ge=0.2, le=1.0)] = 1.0,
    min_det_score: Annotated[float, Form(ge=0.1, le=0.95)] = 0.42,
) -> VideoTestResultRead:
    enforce_college_scope(principal, college_id)
    raw_bytes = await file.read()
    return await run_in_threadpool(
        analyze_uploaded_cctv_video,
        db,
        college_id=college_id,
        actor_user_id=principal.user_id,
        filename=file.filename or "sample.mp4",
        raw_bytes=raw_bytes,
        sample_count=sample_count,
        dry_run=dry_run,
        camera_id=camera_id or None,
        timetable_entry_id=timetable_entry_id or None,
        session_date=session_date,
        tile_grid=tile_grid,
        roi_top_pct=roi_top_pct,
        roi_bottom_pct=roi_bottom_pct,
        roi_left_pct=roi_left_pct,
        roi_right_pct=roi_right_pct,
        min_det_score=min_det_score,
    )
