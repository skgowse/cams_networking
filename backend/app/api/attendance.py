from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attendance.query_service import (
    get_scoped_session_detail,
    get_student_personal_attendance,
    list_scoped_attendance_sessions,
)
from app.attendance.verification_service import (
    approve_session_by_faculty,
    create_correction_request,
    resolve_correction_request,
    save_faculty_draft,
    submit_approved_to_ecap,
)
from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    require_roles,
)
from app.db.session import get_db
from app.models.attendance import (
    AttendanceRecord,
    AttendanceSession,
    CorrectionRequest,
    EcapSubmission,
)
from app.models.college import College
from app.schemas.timetable import (
    AttendanceSessionDetailRead,
    AttendanceSessionSummaryRead,
    StudentAttendanceSummary,
)
from app.schemas.verification import (
    ApprovalRead,
    ApproveAttendanceRequest,
    CorrectionRequestCreate,
    CorrectionRequestRead,
    CorrectionRequestResolve,
    EcapSubmissionRead,
    SaveDraftRequest,
    SubmitEcapRequest,
)

router = APIRouter(prefix="/attendance/colleges/{college_id}", tags=["Attendance & Verification"])


@router.get("/sessions", response_model=list[AttendanceSessionSummaryRead])
def list_attendance_sessions(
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
) -> list[AttendanceSessionSummaryRead]:
    enforce_college_scope(principal, college_id)
    if db.get(College, college_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")
    return list_scoped_attendance_sessions(db, college_id=college_id, principal=principal)


@router.get("/sessions/{session_id}", response_model=AttendanceSessionDetailRead)
def get_attendance_session_detail(
    college_id: str,
    session_id: str,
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
) -> AttendanceSessionDetailRead:
    enforce_college_scope(principal, college_id)
    return get_scoped_session_detail(
        db, college_id=college_id, session_id=session_id, principal=principal
    )


@router.post("/sessions/{session_id}/draft", response_model=AttendanceSessionDetailRead)
def save_draft(
    college_id: str,
    session_id: str,
    payload: SaveDraftRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(RoleName.FACULTY))],
    db: Session = Depends(get_db),
) -> AttendanceSessionDetailRead:
    enforce_college_scope(principal, college_id)
    return save_faculty_draft(
        db, college_id=college_id, session_id=session_id, payload=payload, principal=principal
    )


@router.post("/sessions/{session_id}/approve", response_model=ApprovalRead)
def approve_attendance(
    college_id: str,
    session_id: str,
    payload: ApproveAttendanceRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(RoleName.FACULTY))],
    db: Session = Depends(get_db),
) -> ApprovalRead:
    enforce_college_scope(principal, college_id)
    return approve_session_by_faculty(
        db, college_id=college_id, session_id=session_id, payload=payload, principal=principal
    )


@router.post("/sessions/{session_id}/submit-ecap", response_model=EcapSubmissionRead)
def submit_to_ecap(
    college_id: str,
    session_id: str,
    payload: SubmitEcapRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(RoleName.FACULTY))],
    db: Session = Depends(get_db),
) -> EcapSubmissionRead:
    enforce_college_scope(principal, college_id)
    return submit_approved_to_ecap(
        db,
        college_id=college_id,
        session_id=session_id,
        principal=principal,
        simulate_failure=payload.simulate_failure,
    )


@router.get("/sessions/{session_id}/ecap-submissions", response_model=list[EcapSubmissionRead])
def list_session_ecap_submissions(
    college_id: str,
    session_id: str,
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
) -> list[EcapSubmissionRead]:
    enforce_college_scope(principal, college_id)
    detail = get_scoped_session_detail(
        db, college_id=college_id, session_id=session_id, principal=principal
    )
    subs = (
        db.execute(
            select(EcapSubmission)
            .where(EcapSubmission.session_id == session_id)
            .order_by(EcapSubmission.created_at.desc())
        )
        .scalars()
        .all()
    )
    out: list[EcapSubmissionRead] = []
    for sub in subs:
        item = EcapSubmissionRead.model_validate(sub)
        item.simulated = sub.adapter_mode == "simulated"
        item.session_status = detail.session.status
        out.append(item)
    return out


@router.get("/my-attendance", response_model=StudentAttendanceSummary)
def get_my_attendance(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(RoleName.STUDENT))],
    db: Session = Depends(get_db),
) -> StudentAttendanceSummary:
    enforce_college_scope(principal, college_id)
    return get_student_personal_attendance(db, college_id=college_id, principal=principal)


@router.post(
    "/records/{record_id}/corrections",
    response_model=CorrectionRequestRead,
    status_code=status.HTTP_201_CREATED,
)
def submit_correction(
    college_id: str,
    record_id: str,
    payload: CorrectionRequestCreate,
    principal: Annotated[
        CurrentPrincipal, Depends(require_roles(RoleName.STUDENT, RoleName.FACULTY))
    ],
    db: Session = Depends(get_db),
) -> CorrectionRequestRead:
    enforce_college_scope(principal, college_id)
    return create_correction_request(
        db, college_id=college_id, record_id=record_id, payload=payload, principal=principal
    )


@router.get("/corrections", response_model=list[CorrectionRequestRead])
def list_corrections(
    college_id: str,
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.HOD)),
    ],
    db: Session = Depends(get_db),
) -> list[CorrectionRequestRead]:
    enforce_college_scope(principal, college_id)
    stmt = (
        select(CorrectionRequest)
        .join(AttendanceRecord, AttendanceRecord.id == CorrectionRequest.record_id)
        .join(AttendanceSession, AttendanceSession.id == AttendanceRecord.session_id)
        .where(AttendanceSession.college_id == college_id)
        .order_by(CorrectionRequest.created_at.desc())
    )
    if RoleName.HOD in principal.roles and principal.department_id:
        stmt = stmt.where(AttendanceSession.department_id == principal.department_id)
    rows = db.execute(stmt).scalars().all()
    return [CorrectionRequestRead.model_validate(r) for r in rows]


@router.patch("/corrections/{correction_id}", response_model=CorrectionRequestRead)
def patch_correction(
    college_id: str,
    correction_id: str,
    payload: CorrectionRequestResolve,
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.HOD)),
    ],
    db: Session = Depends(get_db),
) -> CorrectionRequestRead:
    enforce_college_scope(principal, college_id)
    return resolve_correction_request(
        db,
        college_id=college_id,
        correction_id=correction_id,
        payload=payload,
        principal=principal,
    )
