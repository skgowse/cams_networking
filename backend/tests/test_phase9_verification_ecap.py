from datetime import date, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.attendance.state_machine import InvalidStateTransitionError, validate_transition
from app.core.rbac import RoleName
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AcademicYear,
    Classroom,
    Department,
    Faculty,
    Period,
    Section,
    Student,
    Subject,
    TimetableEntry,
    TimetableVersion,
    User,
)
from app.models.attendance import EcapSubmission
from app.models.enums import AttendanceSessionStatus
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def verify_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSession() as db:
        ensure_initial_super_admin(
            db,
            email="super@smartattend.edu",
            full_name="Root Admin",
            password="SuperPassword#2026",
        )

    def _override_db():
        db: Session = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        yield client, TestingSession
    app.dependency_overrides.clear()


def test_ai_state_machine_cannot_approve_or_submit():
    with pytest.raises(InvalidStateTransitionError):
        validate_transition(
            AttendanceSessionStatus.PENDING_VERIFICATION,
            AttendanceSessionStatus.APPROVED_BY_FACULTY,
            actor_is_ai=True,
        )
    with pytest.raises(InvalidStateTransitionError):
        validate_transition(
            AttendanceSessionStatus.READY_FOR_ECAP,
            AttendanceSessionStatus.POSTED_SUCCESSFULLY,
            actor_is_ai=True,
        )


def test_end_to_end_ai_to_faculty_approval_ecap_retry_and_correction(verify_client):
    client, SessionMaker = verify_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    c1 = client.post(
        "/api/v1/colleges", headers=admin_headers, json={"code": "VER-1", "name": "Verify College"}
    ).json()
    c1_id = c1["id"]

    client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/academics",
        headers=admin_headers,
        json={
            "academic_year_code": "2026-27",
            "academic_year_label": "AY 2026-27",
            "start_date": "2026-07-01",
            "end_date": "2027-05-31",
            "departments": [{"code": "CSE", "name": "Computer Science"}],
            "classrooms": [
                {
                    "department_code": "CSE",
                    "building": "Block F",
                    "floor": "1",
                    "room_number": "F-101",
                }
            ],
        },
    )

    with SessionMaker() as db:
        dept = db.execute(select(Department)).scalar_one()
        ay = db.execute(select(AcademicYear)).scalar_one()
        room = db.execute(select(Classroom)).scalar_one()
        admin_usr = db.execute(select(User)).scalar_one()

        sec = Section(
            college_id=c1_id,
            department_id=dept.id,
            academic_year_id=ay.id,
            code="CSE-5A",
            semester=5,
        )
        subj = Subject(college_id=c1_id, department_id=dept.id, code="CS505", name="AI Systems")
        u_hod = User(
            email="hod@ver.edu",
            full_name="HOD",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=dept.id,
        )
        u_fac1 = User(
            email="fac1@ver.edu",
            full_name="Assigned Prof",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=dept.id,
        )
        u_fac2 = User(
            email="fac2@ver.edu",
            full_name="Other Prof",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=dept.id,
        )
        u_s1 = User(
            email="s1@ver.edu",
            full_name="Student One",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=dept.id,
        )
        u_s2 = User(
            email="s2@ver.edu",
            full_name="Student Two",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=dept.id,
        )
        db.add_all([sec, subj, u_hod, u_fac1, u_fac2, u_s1, u_s2])
        db.flush()

        fac1 = Faculty(
            college_id=c1_id, user_id=u_fac1.id, department_id=dept.id, employee_code="FAC-1"
        )
        fac2 = Faculty(
            college_id=c1_id, user_id=u_fac2.id, department_id=dept.id, employee_code="FAC-2"
        )
        s1 = Student(
            college_id=c1_id,
            user_id=u_s1.id,
            department_id=dept.id,
            section_id=sec.id,
            roll_number="23CS01",
        )
        s2 = Student(
            college_id=c1_id,
            user_id=u_s2.id,
            department_id=dept.id,
            section_id=sec.id,
            roll_number="23CS02",
        )
        period = Period(
            college_id=c1_id,
            department_id=dept.id,
            period_number=1,
            label="P1",
            start_time=time(9, 0),
            end_time=time(9, 50),
        )
        tt_ver = TimetableVersion(
            college_id=c1_id,
            department_id=dept.id,
            academic_year_id=ay.id,
            version_number=1,
            effective_from=date(2026, 7, 1),
            created_by_user_id=admin_usr.id,
        )
        db.add_all([fac1, fac2, s1, s2, period, tt_ver])
        db.flush()

        tt_entry = TimetableEntry(
            college_id=c1_id,
            timetable_version_id=tt_ver.id,
            day_of_week=0,
            period_id=period.id,
            section_id=sec.id,
            subject_id=subj.id,
            faculty_id=fac1.id,
            classroom_id=room.id,
        )
        db.add(tt_entry)
        db.commit()

        dept_id, room_id, tt_id = dept.id, room.id, tt_entry.id
        s1_id, s2_id = s1.id, s2.id
        u_hod_id, u_fac1_id, u_fac2_id, u_s2_id = u_hod.id, u_fac1.id, u_fac2.id, u_s2.id

    def _hdr(uid: str, role: RoleName) -> dict[str, str]:
        tok = create_access_token(
            subject=uid, roles=[role.value], college_id=c1_id, department_id=dept_id
        )
        return {"Authorization": f"Bearer {tok}"}

    hod_hdr = _hdr(u_hod_id, RoleName.HOD)
    fac1_hdr = _hdr(u_fac1_id, RoleName.FACULTY)
    fac2_hdr = _hdr(u_fac2_id, RoleName.FACULTY)
    s2_hdr = _hdr(u_s2_id, RoleName.STUDENT)

    cam = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=admin_headers,
        json={
            "department_id": dept_id,
            "classroom_id": room_id,
            "camera_code": "CAM-F101",
            "name": "F101 Cam",
            "manufacturer": "hikvision",
            "protocol": "rtsp",
        },
    ).json()

    # Enroll s1 with consent; s2 has no biometric template -> AI marks s2 NEEDS_REVIEW
    client.post(
        f"/api/v1/ai/colleges/{c1_id}/students/{s1_id}/consent",
        headers=admin_headers,
        json={"consent_version": "v1.0", "status": "GRANTED"},
    )
    client.post(
        f"/api/v1/ai/colleges/{c1_id}/students/{s1_id}/templates",
        headers=admin_headers,
        json={"embedding": [1.0, 0.0, 0.0, 0.0], "quality_score": 0.95},
    )

    gen = client.post(
        f"/api/v1/ai/colleges/{c1_id}/process-period",
        headers=admin_headers,
        json={
            "timetable_entry_id": tt_id,
            "camera_id": cam["id"],
            "session_date": "2026-12-18",
            "observations": [
                {
                    "frame_index": i,
                    "brightness_score": 0.9,
                    "blur_score": 0.9,
                    "face_quality_score": 0.9,
                    "probe_embedding": [0.99, 0.03, 0.0, 0.0],
                }
                for i in range(3)
            ],
        },
    )
    assert gen.status_code == 200
    sess_id = gen.json()["session_id"]

    # Unapproved session CANNOT be submitted to eCAP -> 409
    unapproved_sub = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/submit-ecap",
        headers=fac1_hdr,
        json={},
    )
    assert unapproved_sub.status_code == 409

    # Unassigned faculty cannot save draft or approve -> 403
    other_fac_draft = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/draft",
        headers=fac2_hdr,
        json={"decisions": [{"student_id": s2_id, "faculty_status": "ABSENT"}]},
    )
    assert other_fac_draft.status_code == 403

    # Cannot approve while s2 is still NEEDS_REVIEW -> 422
    unresolved_approve = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/approve",
        headers=fac1_hdr,
        json={"confirm_approval": True},
    )
    assert unresolved_approve.status_code == 422

    # Assigned faculty resolves s2 -> ABSENT and saves draft
    draft = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/draft",
        headers=fac1_hdr,
        json={
            "decisions": [
                {"student_id": s1_id, "faculty_status": "PRESENT", "review_note": "Verified"},
                {"student_id": s2_id, "faculty_status": "ABSENT", "review_note": "Not in class"},
            ]
        },
    )
    assert draft.status_code == 200
    assert draft.json()["session"]["status"] == "DRAFT_SAVED"
    recs_by_stu = {r["student_id"]: r for r in draft.json()["records"]}

    # Unconfirmed approval fails with 422
    assert (
        client.post(
            f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/approve",
            headers=fac1_hdr,
            json={"confirm_approval": False},
        ).status_code
        == 422
    )

    # Assigned faculty explicitly approves -> READY_FOR_ECAP
    approved = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/approve",
        headers=fac1_hdr,
        json={"confirm_approval": True, "confirmation_note": "Final verified roster"},
    )
    assert approved.status_code == 200
    assert approved.json()["present_count"] == 1
    assert approved.json()["absent_count"] == 1

    # Simulated eCAP failure -> SUBMISSION_FAILED (recoverable)
    failed_sub = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/submit-ecap",
        headers=fac1_hdr,
        json={"simulate_failure": True},
    )
    assert failed_sub.status_code == 200
    assert failed_sub.json()["status"] == "FAILED"
    assert failed_sub.json()["session_status"] == "SUBMISSION_FAILED"
    assert failed_sub.json()["attempt_count"] == 1

    # Safe retry -> POSTED_SUCCESSFULLY without creating duplicate EcapSubmission rows
    retry_sub = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/submit-ecap",
        headers=fac1_hdr,
        json={"simulate_failure": False},
    )
    assert retry_sub.status_code == 200
    assert retry_sub.json()["status"] == "SUCCESS"
    assert retry_sub.json()["simulated"] is True
    assert retry_sub.json()["session_status"] == "POSTED_SUCCESSFULLY"
    assert retry_sub.json()["attempt_count"] == 2
    assert retry_sub.json()["external_reference_id"].startswith("SIM-ECAP-")

    # Subsequent duplicate submit call returns same confirmed submission idempotently
    idem_sub = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}/submit-ecap",
        headers=fac1_hdr,
        json={},
    )
    assert idem_sub.status_code == 200
    assert idem_sub.json()["id"] == retry_sub.json()["id"]

    with SessionMaker() as db:
        all_subs = (
            db.execute(select(EcapSubmission).where(EcapSubmission.session_id == sess_id))
            .scalars()
            .all()
        )
        assert len(all_subs) == 1

    # Post-submission correction request by Student s2 -> approved by HOD
    corr = client.post(
        f"/api/v1/attendance/colleges/{c1_id}/records/{recs_by_stu[s2_id]['id']}/corrections",
        headers=s2_hdr,
        json={"requested_status": "EXCUSED", "reason": "Represented college at hackathon"},
    )
    assert corr.status_code == 201
    corr_id = corr.json()["id"]

    resolved = client.patch(
        f"/api/v1/attendance/colleges/{c1_id}/corrections/{corr_id}",
        headers=hod_hdr,
        json={"decision": "APPROVED"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "APPROVED"
