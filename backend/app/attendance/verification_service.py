from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attendance.query_service import get_scoped_session_detail
from app.attendance.state_machine import (
    InvalidStateTransitionError,
    validate_transition,
)
from app.core.config import get_settings
from app.core.rbac import CurrentPrincipal, RoleName, enforce_department_scope
from app.integrations.ecap import (
    EcapAttendanceEntry,
    EcapSubmissionPayload,
    SimulatedEcapAdapter,
)
from app.models.academic import Faculty, Section, Student, Subject
from app.models.attendance import (
    AttendanceApproval,
    AttendanceRecord,
    AttendanceReview,
    AttendanceSession,
    CorrectionRequest,
    EcapSubmission,
)
from app.models.enums import (
    AttendancePredictionStatus,
    AttendanceSessionStatus,
    CorrectionRequestStatus,
    EcapSubmissionStatus,
    FacultyDecisionStatus,
)
from app.models.operations import Notification
from app.schemas.timetable import AttendanceSessionDetailRead
from app.schemas.verification import (
    ApprovalRead,
    ApproveAttendanceRequest,
    CorrectionRequestCreate,
    CorrectionRequestRead,
    CorrectionRequestResolve,
    EcapSubmissionRead,
    SaveDraftRequest,
)
from app.services.audit import record_audit_log

EDITABLE_STATES = {
    AttendanceSessionStatus.GENERATED,
    AttendanceSessionStatus.PENDING_VERIFICATION,
    AttendanceSessionStatus.NEEDS_REVIEW,
    AttendanceSessionStatus.FACULTY_REVIEW,
    AttendanceSessionStatus.DRAFT_SAVED,
}


def _require_assigned_faculty(
    db: Session,
    *,
    college_id: str,
    session_id: str,
    principal: CurrentPrincipal,
) -> tuple[AttendanceSession, Faculty]:
    sess = db.get(AttendanceSession, session_id)
    if sess is None or sess.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attendance session not found"
        )
    if RoleName.FACULTY not in principal.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only assigned teaching faculty can verify or approve attendance",
        )
    fac = db.execute(
        select(Faculty).where(
            Faculty.user_id == principal.user_id,
            Faculty.college_id == college_id,
        )
    ).scalar_one_or_none()
    if fac is None or fac.id != sess.assigned_faculty_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned class faculty can verify or submit this session",
        )
    return sess, fac


def save_faculty_draft(
    db: Session,
    *,
    college_id: str,
    session_id: str,
    payload: SaveDraftRequest,
    principal: CurrentPrincipal,
) -> AttendanceSessionDetailRead:
    sess, _ = _require_assigned_faculty(
        db, college_id=college_id, session_id=session_id, principal=principal
    )
    if sess.status not in EDITABLE_STATES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session in state {sess.status.value} cannot be edited as a draft",
        )

    try:
        validate_transition(sess.status, AttendanceSessionStatus.DRAFT_SAVED)
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    records_by_student = {r.student_id: r for r in sess.records}
    now = datetime.now(UTC)
    changes: dict[str, str] = {}
    for dec in payload.decisions:
        rec = records_by_student.get(dec.student_id)
        if rec is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Student {dec.student_id} is not in this session roster",
            )
        rec.faculty_status = dec.faculty_status
        rec.reviewed_by_user_id = principal.user_id
        rec.reviewed_at = now
        rec.review_note = dec.review_note
        changes[dec.student_id] = dec.faculty_status.value

    sess.status = AttendanceSessionStatus.DRAFT_SAVED
    db.add(
        AttendanceReview(
            session_id=sess.id,
            reviewer_user_id=principal.user_id,
            action="draft_saved",
            changes_summary_json=changes,
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="attendance.draft_saved",
        resource_type="attendance_session",
        resource_id=sess.id,
        after_state={"updated_count": len(changes)},
    )
    db.commit()
    return get_scoped_session_detail(
        db, college_id=college_id, session_id=session_id, principal=principal
    )


def approve_session_by_faculty(
    db: Session,
    *,
    college_id: str,
    session_id: str,
    payload: ApproveAttendanceRequest,
    principal: CurrentPrincipal,
) -> ApprovalRead:
    if not payload.confirm_approval:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Explicit confirmation is required before approving attendance",
        )

    sess, fac = _require_assigned_faculty(
        db, college_id=college_id, session_id=session_id, principal=principal
    )

    existing_approval = db.execute(
        select(AttendanceApproval).where(AttendanceApproval.session_id == sess.id)
    ).scalar_one_or_none()
    if existing_approval is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Attendance session has already been approved",
        )

    try:
        validate_transition(sess.status, AttendanceSessionStatus.APPROVED_BY_FACULTY)
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    now = datetime.now(UTC)
    present_count = 0
    absent_count = 0
    unresolved: list[str] = []

    for rec in sess.records:
        if rec.faculty_status is None:
            if rec.ai_status == AttendancePredictionStatus.PRESENT:
                rec.faculty_status = FacultyDecisionStatus.PRESENT
            elif rec.ai_status == AttendancePredictionStatus.ABSENT:
                rec.faculty_status = FacultyDecisionStatus.ABSENT
            else:
                unresolved.append(rec.student_id)
                continue
            rec.reviewed_by_user_id = principal.user_id
            rec.reviewed_at = now
        elif rec.faculty_status == FacultyDecisionStatus.NEEDS_REVIEW:
            unresolved.append(rec.student_id)
            continue

        if rec.faculty_status in (
            FacultyDecisionStatus.PRESENT,
            FacultyDecisionStatus.EXCUSED,
        ):
            present_count += 1
        else:
            absent_count += 1

    if unresolved:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"{len(unresolved)} student(s) still require review (NEEDS_REVIEW); "
                "resolve all uncertain predictions before approving."
            ),
        )

    approval = AttendanceApproval(
        session_id=sess.id,
        approved_by_faculty_id=fac.id,
        approved_by_user_id=principal.user_id,
        present_count=present_count,
        absent_count=absent_count,
        approved_at=now,
    )
    db.add(approval)
    db.flush()

    sess.status = AttendanceSessionStatus.READY_FOR_ECAP
    sess.approved_at = now

    db.add(
        AttendanceReview(
            session_id=sess.id,
            reviewer_user_id=principal.user_id,
            action="approved_by_faculty",
            changes_summary_json={
                "present_count": present_count,
                "absent_count": absent_count,
                "note": payload.confirmation_note,
            },
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="attendance.approved_by_faculty",
        resource_type="attendance_session",
        resource_id=sess.id,
        after_state={
            "approval_id": approval.id,
            "present_count": present_count,
            "absent_count": absent_count,
        },
    )
    db.commit()
    db.refresh(approval)
    return ApprovalRead.model_validate(approval)


def submit_approved_to_ecap(
    db: Session,
    *,
    college_id: str,
    session_id: str,
    principal: CurrentPrincipal,
    simulate_failure: bool = False,
) -> EcapSubmissionRead:
    sess, fac = _require_assigned_faculty(
        db, college_id=college_id, session_id=session_id, principal=principal
    )

    approval = db.execute(
        select(AttendanceApproval).where(AttendanceApproval.session_id == sess.id)
    ).scalar_one_or_none()
    if approval is None or sess.status not in {
        AttendanceSessionStatus.APPROVED_BY_FACULTY,
        AttendanceSessionStatus.READY_FOR_ECAP,
        AttendanceSessionStatus.SUBMISSION_FAILED,
        AttendanceSessionStatus.POSTED_SUCCESSFULLY,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Submission blocked: attendance must be explicitly approved by assigned faculty "
                "before eCAP submission."
            ),
        )

    idempotency_key = f"ecap-{sess.id}-{approval.id}"
    existing_sub = db.execute(
        select(EcapSubmission).where(EcapSubmission.idempotency_key == idempotency_key)
    ).scalar_one_or_none()

    if existing_sub is not None and existing_sub.status == EcapSubmissionStatus.SUCCESS:
        out = EcapSubmissionRead.model_validate(existing_sub)
        out.simulated = existing_sub.adapter_mode == "simulated"
        out.session_status = sess.status
        return out

    settings = get_settings()
    now = datetime.now(UTC)
    if existing_sub is None:
        sub = EcapSubmission(
            session_id=sess.id,
            approval_id=approval.id,
            idempotency_key=idempotency_key,
            adapter_mode=settings.ECAP_ADAPTER_MODE,
            status=EcapSubmissionStatus.IN_PROGRESS,
            attempt_count=1,
            submitted_by_user_id=principal.user_id,
            submitted_at=now,
        )
        db.add(sub)
    else:
        sub = existing_sub
        sub.status = EcapSubmissionStatus.IN_PROGRESS
        sub.attempt_count += 1
        sub.submitted_at = now
        sub.error_message = None

    sess.status = AttendanceSessionStatus.SUBMISSION_IN_PROGRESS
    db.flush()

    sec = db.get(Section, sess.section_id)
    subj = db.get(Subject, sess.subject_id)
    stu_map = {
        s.id: s
        for s in db.execute(select(Student).where(Student.section_id == sess.section_id))
        .scalars()
        .all()
    }
    entries = [
        EcapAttendanceEntry(
            ecap_student_id=(
                stu_map[r.student_id].ecap_student_id or stu_map[r.student_id].roll_number
            ),
            roll_number=stu_map[r.student_id].roll_number,
            status=(r.faculty_status or FacultyDecisionStatus.ABSENT).value,
        )
        for r in sess.records
        if r.student_id in stu_map
    ]

    adapter = SimulatedEcapAdapter()
    result = adapter.submit_attendance(
        EcapSubmissionPayload(
            idempotency_key=idempotency_key,
            session_id=sess.id,
            approval_id=approval.id,
            ecap_faculty_id=fac.ecap_faculty_id or fac.employee_code,
            ecap_subject_code=(subj.ecap_subject_code or subj.code) if subj else "UNKNOWN",
            ecap_batch_code=(sec.ecap_batch_code or sec.code) if sec else "UNKNOWN",
            session_date=sess.session_date.isoformat(),
            entries=entries,
        ),
        simulate_failure=simulate_failure,
    )

    if result.accepted:
        sub.status = EcapSubmissionStatus.SUCCESS
        sub.external_reference_id = result.external_reference_id
        sub.confirmed_at = result.confirmed_at
        sess.status = AttendanceSessionStatus.POSTED_SUCCESSFULLY
        sess.ecap_posted_at = result.confirmed_at
        notif_title = "Attendance Posted to eCAP"
    else:
        sub.status = EcapSubmissionStatus.FAILED
        sub.error_message = result.message
        sess.status = AttendanceSessionStatus.SUBMISSION_FAILED
        notif_title = "eCAP Submission Failed — Retry Available"

    db.add(
        Notification(
            user_id=principal.user_id,
            category="ecap_submission",
            title=notif_title,
            message=result.message,
            is_read=False,
        )
    )
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="attendance.ecap_submitted" if result.accepted else "attendance.ecap_failed",
        resource_type="ecap_submission",
        resource_id=sub.id,
        after_state={
            "status": sub.status.value,
            "attempt_count": sub.attempt_count,
            "external_reference_id": sub.external_reference_id,
        },
    )
    db.commit()
    db.refresh(sub)

    out = EcapSubmissionRead.model_validate(sub)
    out.simulated = result.simulated
    out.session_status = sess.status
    return out


def create_correction_request(
    db: Session,
    *,
    college_id: str,
    record_id: str,
    payload: CorrectionRequestCreate,
    principal: CurrentPrincipal,
) -> CorrectionRequestRead:
    rec = db.get(AttendanceRecord, record_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found"
        )
    sess = db.get(AttendanceSession, rec.session_id)
    if sess is None or sess.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    if RoleName.STUDENT in principal.roles:
        stu = db.execute(
            select(Student).where(
                Student.user_id == principal.user_id, Student.id == rec.student_id
            )
        ).scalar_one_or_none()
        if stu is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students can only request corrections for their own attendance records",
            )
    elif RoleName.FACULTY in principal.roles:
        fac = db.execute(
            select(Faculty).where(
                Faculty.user_id == principal.user_id, Faculty.id == sess.assigned_faculty_id
            )
        ).scalar_one_or_none()
        if fac is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Faculty can only request corrections for assigned sessions",
            )
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    req = CorrectionRequest(
        record_id=rec.id,
        requested_by_user_id=principal.user_id,
        requested_status=payload.requested_status,
        reason=payload.reason.strip(),
        status=CorrectionRequestStatus.PENDING,
    )
    db.add(req)
    db.flush()

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="attendance.correction_requested",
        resource_type="correction_request",
        resource_id=req.id,
        after_state={"requested_status": payload.requested_status.value},
    )
    db.commit()
    db.refresh(req)
    return CorrectionRequestRead.model_validate(req)


def resolve_correction_request(
    db: Session,
    *,
    college_id: str,
    correction_id: str,
    payload: CorrectionRequestResolve,
    principal: CurrentPrincipal,
) -> CorrectionRequestRead:
    req = db.get(CorrectionRequest, correction_id)
    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Correction request not found"
        )
    rec = db.get(AttendanceRecord, req.record_id)
    sess = db.get(AttendanceSession, rec.session_id) if rec else None
    if rec is None or sess is None or sess.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    enforce_department_scope(principal, sess.department_id)
    if payload.decision == CorrectionRequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Resolution decision must be APPROVED or REJECTED",
        )

    req.status = payload.decision
    if payload.decision == CorrectionRequestStatus.APPROVED:
        rec.faculty_status = req.requested_status
        rec.reviewed_by_user_id = principal.user_id
        rec.reviewed_at = datetime.now(UTC)
        db.add(
            AttendanceReview(
                session_id=sess.id,
                reviewer_user_id=principal.user_id,
                action="correction_approved",
                changes_summary_json={
                    "record_id": rec.id,
                    "new_status": req.requested_status.value,
                },
                created_at=datetime.now(UTC),
            )
        )

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="attendance.correction_resolved",
        resource_type="correction_request",
        resource_id=req.id,
        after_state={"decision": payload.decision.value},
    )
    db.commit()
    db.refresh(req)
    return CorrectionRequestRead.model_validate(req)
