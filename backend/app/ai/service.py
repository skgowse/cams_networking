import json
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.pipeline import (
    FrameObservation,
    TemporalRuleConfig,
    evaluate_predictions,
    run_temporal_attendance_pipeline,
)
from app.core.config import get_settings
from app.core.security import SecretBox
from app.models.academic import Section, Student
from app.models.attendance import (
    AttendanceEvidence,
    AttendanceRecord,
    AttendanceSession,
    BiometricConsent,
    ModelVersion,
    StudentFaceTemplate,
    TimetableEntry,
)
from app.models.cctv import Camera
from app.models.enums import (
    AttendancePredictionStatus,
    AttendanceSessionStatus,
    BiometricConsentStatus,
)
from app.schemas.ai import (
    EvaluationScenarioRequest,
    FaceTemplateEnrollRequest,
    GeneratedAttendanceRecordRead,
    GeneratedAttendanceSessionRead,
    ModelVersionCreate,
    ProcessPeriodAttendanceRequest,
)
from app.services.audit import record_audit_log
from app.streaming.proxy import sample_frames_for_ai

IMMUTABLE_SESSION_STATES = {
    AttendanceSessionStatus.APPROVED_BY_FACULTY,
    AttendanceSessionStatus.READY_FOR_ECAP,
    AttendanceSessionStatus.SUBMISSION_IN_PROGRESS,
    AttendanceSessionStatus.POSTED_SUCCESSFULLY,
}


def register_model_version(
    db: Session, *, payload: ModelVersionCreate, actor_user_id: str
) -> ModelVersion:
    if payload.review_threshold >= payload.present_threshold:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="review_threshold must be strictly less than present_threshold",
        )
    if payload.is_active:
        for existing in db.execute(select(ModelVersion).where(ModelVersion.is_active)).scalars():
            existing.is_active = False

    mv = ModelVersion(
        name=payload.name.strip(),
        version_tag=payload.version_tag.strip(),
        detector_backend=payload.detector_backend.strip(),
        recognizer_backend=payload.recognizer_backend.strip(),
        present_threshold=payload.present_threshold,
        review_threshold=payload.review_threshold,
        is_active=payload.is_active,
    )
    db.add(mv)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Model version tag already exists for this model name",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        action="ai.model_version.registered",
        resource_type="model_version",
        resource_id=mv.id,
        after_state={"name": mv.name, "version_tag": mv.version_tag, "is_active": mv.is_active},
    )
    db.commit()
    db.refresh(mv)
    return mv


def ensure_default_model_version(db: Session) -> ModelVersion:
    active = db.execute(
        select(ModelVersion).where(ModelVersion.is_active).limit(1)
    ).scalar_one_or_none()
    if active is not None:
        return active
    settings = get_settings()
    mv = ModelVersion(
        name="SmartAttend-FacePipeline",
        version_tag="v0.1.0-baseline",
        detector_backend="configurable_detector",
        recognizer_backend="cosine_embedding",
        present_threshold=settings.AI_MIN_CONFIDENCE_PRESENT,
        review_threshold=settings.AI_MIN_CONFIDENCE_REVIEW,
        is_active=True,
    )
    db.add(mv)
    db.commit()
    db.refresh(mv)
    return mv


def update_biometric_consent(
    db: Session,
    *,
    student: Student,
    consent_version: str,
    consent_status: BiometricConsentStatus,
    actor_user_id: str,
) -> BiometricConsent:
    now = datetime.now(UTC)
    consent = db.execute(
        select(BiometricConsent).where(BiometricConsent.student_id == student.id)
    ).scalar_one_or_none()
    if consent is None:
        consent = BiometricConsent(
            student_id=student.id,
            consent_version=consent_version,
            status=consent_status,
        )
        db.add(consent)
    else:
        consent.consent_version = consent_version
        consent.status = consent_status

    if consent_status == BiometricConsentStatus.GRANTED:
        consent.consented_at = now
        consent.revoked_at = None
        student.alternative_verification_required = False
    elif consent_status in (
        BiometricConsentStatus.REVOKED,
        BiometricConsentStatus.ALTERNATIVE_VERIFICATION,
    ):
        consent.revoked_at = now
        if consent_status == BiometricConsentStatus.ALTERNATIVE_VERIFICATION:
            student.alternative_verification_required = True
        for tpl in db.execute(
            select(StudentFaceTemplate).where(
                StudentFaceTemplate.student_id == student.id,
                StudentFaceTemplate.is_active,
            )
        ).scalars():
            tpl.is_active = False

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=student.college_id,
        action="ai.biometric_consent.updated",
        resource_type="student",
        resource_id=student.id,
        after_state={"status": consent_status.value, "consent_version": consent_version},
    )
    db.commit()
    db.refresh(consent)
    return consent


def enroll_face_template(
    db: Session,
    *,
    student: Student,
    payload: FaceTemplateEnrollRequest,
    actor_user_id: str,
) -> StudentFaceTemplate:
    consent = db.execute(
        select(BiometricConsent).where(BiometricConsent.student_id == student.id)
    ).scalar_one_or_none()
    if consent is None or consent.status != BiometricConsentStatus.GRANTED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit GRANTED biometric consent is required before enrolling templates",
        )
    if student.alternative_verification_required:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is configured for alternative manual verification",
        )

    mv = (
        db.get(ModelVersion, payload.model_version_id)
        if payload.model_version_id
        else ensure_default_model_version(db)
    )
    if mv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model version not found")

    encrypted = SecretBox().encrypt(json.dumps(payload.embedding))
    tpl = StudentFaceTemplate(
        student_id=student.id,
        model_version_id=mv.id,
        encrypted_embedding=encrypted,
        quality_score=payload.quality_score,
        is_active=True,
    )
    db.add(tpl)
    db.flush()

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=student.college_id,
        action="ai.face_template.enrolled",
        resource_type="student_face_template",
        resource_id=tpl.id,
        after_state={"student_id": student.id, "quality_score": payload.quality_score},
    )
    db.commit()
    db.refresh(tpl)
    return tpl


def process_period_attendance_with_ai(
    db: Session,
    *,
    college_id: str,
    payload: ProcessPeriodAttendanceRequest,
    actor_user_id: str,
) -> GeneratedAttendanceSessionRead:
    settings = get_settings()
    if not settings.AI_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "AI inference subsystem is currently disabled; "
                "networking and monitoring remain operational."
            ),
        )

    tt = db.get(TimetableEntry, payload.timetable_entry_id)
    if tt is None or tt.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Timetable entry not found in college"
        )
    cam = db.get(Camera, payload.camera_id)
    if cam is None or cam.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found in college"
        )

    existing_session = db.execute(
        select(AttendanceSession).where(
            AttendanceSession.timetable_entry_id == tt.id,
            AttendanceSession.session_date == payload.session_date,
        )
    ).scalar_one_or_none()
    if existing_session is not None and existing_session.status in IMMUTABLE_SESSION_STATES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot overwrite faculty-approved or eCAP-submitted attendance session",
        )

    # Pull controlled frames exclusively via backend streaming proxy
    sampled_frames = sample_frames_for_ai(db, camera_id=cam.id, count=payload.sample_count)
    if not sampled_frames:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Streaming proxy returned no sampled frames",
        )

    students = list(
        db.execute(
            select(Student).where(
                Student.college_id == college_id,
                Student.section_id == tt.section_id,
            )
        )
        .scalars()
        .all()
    )
    roster_ids = [s.id for s in students]
    alt_ids = {s.id for s in students if s.alternative_verification_required}

    box = SecretBox()
    enrolled_vectors: dict[str, list[list[float]]] = {}
    for stu in students:
        if stu.id in alt_ids:
            continue
        consent = db.execute(
            select(BiometricConsent).where(BiometricConsent.student_id == stu.id)
        ).scalar_one_or_none()
        if consent is None or consent.status != BiometricConsentStatus.GRANTED:
            continue
        tpls = (
            db.execute(
                select(StudentFaceTemplate).where(
                    StudentFaceTemplate.student_id == stu.id,
                    StudentFaceTemplate.is_active,
                )
            )
            .scalars()
            .all()
        )
        if tpls:
            enrolled_vectors[stu.id] = [
                json.loads(box.decrypt(t.encrypted_embedding)) for t in tpls
            ]

    mv = ensure_default_model_version(db)
    rule_cfg = TemporalRuleConfig(
        present_threshold=mv.present_threshold,
        review_threshold=mv.review_threshold,
        min_frames_for_present=settings.AI_MIN_FRAMES_FOR_PRESENT,
    )

    now = datetime.now(UTC)
    observations = [
        FrameObservation(
            frame_index=obs.frame_index,
            captured_at=sampled_frames[obs.frame_index % len(sampled_frames)].captured_at,
            brightness_score=obs.brightness_score,
            blur_score=obs.blur_score,
            face_quality_score=obs.face_quality_score,
            probe_embedding=obs.probe_embedding,
            bounding_box=obs.bounding_box,
            face_embeddings=obs.face_embeddings or None,
            face_boxes=obs.face_boxes or None,
        )
        for obs in payload.observations
    ]

    predictions = run_temporal_attendance_pipeline(
        roster_student_ids=roster_ids,
        alternative_verification_ids=alt_ids,
        enrolled_templates=enrolled_vectors,
        observations=observations,
        config=rule_cfg,
    )

    needs_review = any(p.ai_status == AttendancePredictionStatus.NEEDS_REVIEW for p in predictions)
    # AI can ONLY land in PENDING_VERIFICATION or NEEDS_REVIEW; NEVER approved or submitted
    session_status = (
        AttendanceSessionStatus.NEEDS_REVIEW
        if needs_review
        else AttendanceSessionStatus.PENDING_VERIFICATION
    )

    if existing_session is None:
        sec_obj = db.get(Section, tt.section_id)
        dept_id = sec_obj.department_id if sec_obj else cam.department_id
        session_obj = AttendanceSession(
            college_id=college_id,
            timetable_entry_id=tt.id,
            department_id=dept_id,
            section_id=tt.section_id,
            subject_id=tt.subject_id,
            assigned_faculty_id=tt.faculty_id,
            classroom_id=tt.classroom_id,
            camera_id=cam.id,
            model_version_id=mv.id,
            session_date=payload.session_date,
            status=session_status,
            ai_generated_at=now,
        )
        db.add(session_obj)
        db.flush()
    else:
        session_obj = existing_session
        session_obj.status = session_status
        session_obj.camera_id = cam.id
        session_obj.model_version_id = mv.id
        session_obj.ai_generated_at = now
        for old_rec in list(session_obj.records):
            db.delete(old_rec)
        db.flush()

    expires_at = now + timedelta(days=30)
    record_reads: list[GeneratedAttendanceRecordRead] = []
    for pred in predictions:
        rec = AttendanceRecord(
            session_id=session_obj.id,
            student_id=pred.student_id,
            ai_status=pred.ai_status,
            ai_confidence=pred.confidence,
            ai_frames_matched=pred.frames_matched,
            ai_processed_at=now,
            faculty_status=None,  # Strictly separated from faculty verification
        )
        db.add(rec)
        db.flush()

        for ev in pred.evidence_frames:
            db.add(
                AttendanceEvidence(
                    record_id=rec.id,
                    frame_timestamp=ev["frame_timestamp"],
                    confidence=ev["confidence"],
                    bounding_box_json=ev["bounding_box_json"],
                    expires_at=expires_at,
                )
            )

        record_reads.append(
            GeneratedAttendanceRecordRead(
                record_id=rec.id,
                student_id=rec.student_id,
                ai_status=rec.ai_status,
                ai_confidence=rec.ai_confidence,
                ai_frames_matched=rec.ai_frames_matched,
                faculty_status=None,
            )
        )

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="ai.attendance.generated",
        resource_type="attendance_session",
        resource_id=session_obj.id,
        after_state={
            "status": session_obj.status.value,
            "model_version": mv.version_tag,
            "student_count": len(record_reads),
            "ai_can_submit_to_ecap": False,
        },
    )
    db.commit()

    return GeneratedAttendanceSessionRead(
        session_id=session_obj.id,
        college_id=college_id,
        timetable_entry_id=tt.id,
        session_date=payload.session_date,
        status=session_obj.status,
        model_version_tag=mv.version_tag,
        ai_can_submit_to_ecap=False,
        records=record_reads,
    )


def run_benchmark_evaluation(payload: EvaluationScenarioRequest) -> dict:
    now = datetime.now(UTC)
    observations = [
        FrameObservation(
            frame_index=obs.frame_index,
            captured_at=now,
            brightness_score=obs.brightness_score,
            blur_score=obs.blur_score,
            face_quality_score=obs.face_quality_score,
            probe_embedding=obs.probe_embedding,
            bounding_box=obs.bounding_box,
        )
        for obs in payload.observations
    ]
    enrolled = {sid: [vec] for sid, vec in payload.enrolled_templates.items()}
    predictions = run_temporal_attendance_pipeline(
        roster_student_ids=sorted(payload.enrolled_templates.keys()),
        alternative_verification_ids=set(),
        enrolled_templates=enrolled,
        observations=observations,
        config=TemporalRuleConfig(
            present_threshold=payload.present_threshold,
            review_threshold=payload.review_threshold,
            min_frames_for_present=payload.min_frames_for_present,
        ),
    )
    return evaluate_predictions(
        ground_truth_present=set(payload.ground_truth_present),
        predictions=predictions,
    )


def enroll_student_from_photo(
    db: Session,
    *,
    student: Student,
    raw_bytes: bytes,
    actor_user_id: str,
    model_version_id: str | None = None,
) -> StudentFaceTemplate:
    import cv2
    import numpy as np

    from app.ai.detector import ClassroomRoi, detect_faces_tiled

    if not raw_bytes or len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enrollment photo must be non-empty and under 10 MB.",
        )

    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to decode image file. Upload a valid JPEG/PNG/WEBP photo.",
        )

    faces, _, _ = detect_faces_tiled(img, roi=ClassroomRoi(), tile_grid="1x1", min_det_score=0.35)
    if not faces:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="No face detected in uploaded enrollment photo.",
        )
    largest = max(faces, key=lambda f: f.w * f.h)
    if not largest.embedding:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unable to extract face embedding from uploaded photo.",
        )

    return enroll_face_template(
        db,
        student=student,
        payload=FaceTemplateEnrollRequest(
            model_version_id=model_version_id,
            embedding=largest.embedding,
            quality_score=round(min(1.0, max(0.5, largest.det_score)), 4),
        ),
        actor_user_id=actor_user_id,
    )
