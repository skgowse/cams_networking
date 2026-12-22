from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import CurrentPrincipal, RoleName, enforce_department_scope
from app.models.academic import Classroom, Faculty, Section, Student, Subject
from app.models.attendance import AttendanceRecord, AttendanceSession
from app.models.enums import AttendancePredictionStatus, FacultyDecisionStatus
from app.models.identity import User
from app.schemas.timetable import (
    AttendanceRecordDetailRead,
    AttendanceSessionDetailRead,
    AttendanceSessionSummaryRead,
    StudentAttendanceHistoryItem,
    StudentAttendanceSummary,
)


def _summarize_session(db: Session, sess: AttendanceSession) -> AttendanceSessionSummaryRead:
    sec = db.get(Section, sess.section_id)
    sub = db.get(Subject, sess.subject_id)
    room = db.get(Classroom, sess.classroom_id)
    fac = db.get(Faculty, sess.assigned_faculty_id)
    fac_user = db.get(User, fac.user_id) if fac else None

    recs = sess.records
    return AttendanceSessionSummaryRead(
        id=sess.id,
        college_id=sess.college_id,
        timetable_entry_id=sess.timetable_entry_id,
        department_id=sess.department_id,
        section_id=sess.section_id,
        section_code=sec.code if sec else "",
        subject_id=sess.subject_id,
        subject_code=sub.code if sub else "",
        subject_name=sub.name if sub else "",
        assigned_faculty_id=sess.assigned_faculty_id,
        faculty_name=fac_user.full_name if fac_user else "",
        classroom_label=f"{room.building} / {room.room_number}" if room else "",
        session_date=sess.session_date,
        status=sess.status,
        ai_generated_at=sess.ai_generated_at,
        approved_at=sess.approved_at,
        ecap_posted_at=sess.ecap_posted_at,
        total_students=len(recs),
        ai_present_count=sum(
            1 for r in recs if r.ai_status == AttendancePredictionStatus.PRESENT
        ),
        ai_absent_count=sum(
            1 for r in recs if r.ai_status == AttendancePredictionStatus.ABSENT
        ),
        needs_review_count=sum(
            1 for r in recs if r.ai_status == AttendancePredictionStatus.NEEDS_REVIEW
        ),
    )


def list_scoped_attendance_sessions(
    db: Session,
    *,
    college_id: str,
    principal: CurrentPrincipal,
) -> list[AttendanceSessionSummaryRead]:
    stmt = (
        select(AttendanceSession)
        .where(AttendanceSession.college_id == college_id)
        .order_by(AttendanceSession.session_date.desc(), AttendanceSession.created_at.desc())
    )

    if any(
        r in principal.roles
        for r in (RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.PRINCIPAL)
    ):
        pass
    elif RoleName.HOD in principal.roles:
        if not principal.department_id:
            return []
        stmt = stmt.where(AttendanceSession.department_id == principal.department_id)
    elif RoleName.FACULTY in principal.roles:
        fac = db.execute(
            select(Faculty).where(Faculty.user_id == principal.user_id)
        ).scalar_one_or_none()
        if fac is None:
            return []
        stmt = stmt.where(AttendanceSession.assigned_faculty_id == fac.id)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to list class attendance sessions",
        )

    sessions = list(db.execute(stmt).scalars().all())
    return [_summarize_session(db, s) for s in sessions]


def get_scoped_session_detail(
    db: Session,
    *,
    college_id: str,
    session_id: str,
    principal: CurrentPrincipal,
) -> AttendanceSessionDetailRead:
    sess = db.get(AttendanceSession, session_id)
    if sess is None or sess.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attendance session not found"
        )

    if any(
        r in principal.roles
        for r in (RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN, RoleName.PRINCIPAL)
    ):
        pass
    elif RoleName.HOD in principal.roles:
        enforce_department_scope(principal, sess.department_id)
    elif RoleName.FACULTY in principal.roles:
        fac = db.execute(
            select(Faculty).where(Faculty.user_id == principal.user_id)
        ).scalar_one_or_none()
        if fac is None or fac.id != sess.assigned_faculty_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Faculty can only view attendance sessions assigned to them",
            )
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    stu_rows = db.execute(
        select(Student, User)
        .join(User, User.id == Student.user_id)
        .where(Student.college_id == college_id)
    ).all()
    stu_map = {s.id: (s.roll_number, u.full_name) for s, u in stu_rows}

    records = [
        AttendanceRecordDetailRead(
            id=r.id,
            student_id=r.student_id,
            roll_number=stu_map.get(r.student_id, ("—", "Unknown"))[0],
            student_name=stu_map.get(r.student_id, ("—", "Unknown"))[1],
            ai_status=r.ai_status,
            ai_confidence=r.ai_confidence,
            ai_frames_matched=r.ai_frames_matched,
            faculty_status=r.faculty_status,
            review_note=r.review_note,
        )
        for r in sorted(sess.records, key=lambda rec: stu_map.get(rec.student_id, ("", ""))[0])
    ]

    return AttendanceSessionDetailRead(
        session=_summarize_session(db, sess),
        records=records,
    )


def get_student_personal_attendance(
    db: Session,
    *,
    college_id: str,
    principal: CurrentPrincipal,
) -> StudentAttendanceSummary:
    student = db.execute(
        select(Student).where(
            Student.user_id == principal.user_id,
            Student.college_id == college_id,
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found in college"
        )

    rows = db.execute(
        select(AttendanceRecord, AttendanceSession, Subject)
        .join(AttendanceSession, AttendanceSession.id == AttendanceRecord.session_id)
        .join(Subject, Subject.id == AttendanceSession.subject_id)
        .where(AttendanceRecord.student_id == student.id)
        .order_by(AttendanceSession.session_date.desc())
    ).all()

    history: list[StudentAttendanceHistoryItem] = []
    present = absent = pending = 0
    for rec, sess, subj in rows:
        if rec.faculty_status is None:
            pending += 1
            eff = f"PENDING ({rec.ai_status.value})"
        elif rec.faculty_status in (
            FacultyDecisionStatus.PRESENT,
            FacultyDecisionStatus.EXCUSED,
        ):
            present += 1
            eff = rec.faculty_status.value
        else:
            absent += 1
            eff = rec.faculty_status.value

        history.append(
            StudentAttendanceHistoryItem(
                session_id=sess.id,
                session_date=sess.session_date,
                subject_code=subj.code,
                subject_name=subj.name,
                session_status=sess.status,
                ai_status=rec.ai_status,
                faculty_status=rec.faculty_status,
                effective_status=eff,
            )
        )

    decided = present + absent
    pct = round((present / decided) * 100.0, 2) if decided > 0 else 0.0
    return StudentAttendanceSummary(
        student_id=student.id,
        roll_number=student.roll_number,
        total_sessions=len(history),
        present_count=present,
        absent_count=absent,
        pending_count=pending,
        attendance_percentage=pct,
        history=history,
    )
