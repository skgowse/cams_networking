from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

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
    Section,
    Student,
    Subject,
    User,
)
from app.models.attendance import AttendanceRecord, AttendanceSession
from app.models.enums import AttendancePredictionStatus, AttendanceSessionStatus
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def tt_client():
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


def test_hod_timetable_conflicts_and_scoped_attendance(tt_client):
    client, SessionMaker = tt_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    c1 = client.post(
        "/api/v1/colleges", headers=admin_headers, json={"code": "TT-1", "name": "TT College"}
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
            "departments": [
                {"code": "CSE", "name": "Computer Science"},
                {"code": "ECE", "name": "Electronics"},
            ],
            "classrooms": [
                {
                    "department_code": "CSE",
                    "building": "Block A",
                    "floor": "1",
                    "room_number": "A-101",
                },
                {
                    "department_code": "CSE",
                    "building": "Block A",
                    "floor": "1",
                    "room_number": "A-102",
                },
            ],
        },
    )

    with SessionMaker() as db:
        cse = db.execute(select(Department).where(Department.code == "CSE")).scalar_one()
        ece = db.execute(select(Department).where(Department.code == "ECE")).scalar_one()
        ay = db.execute(select(AcademicYear)).scalar_one()
        rooms = db.execute(select(Classroom).order_by(Classroom.room_number)).scalars().all()

        sec_a = Section(
            college_id=c1_id,
            department_id=cse.id,
            academic_year_id=ay.id,
            code="CSE-A",
            semester=5,
        )
        sec_b = Section(
            college_id=c1_id,
            department_id=cse.id,
            academic_year_id=ay.id,
            code="CSE-B",
            semester=5,
        )
        subj = Subject(college_id=c1_id, department_id=cse.id, code="CS501", name="OS")
        u_hod = User(
            email="hod.cse@college.edu",
            full_name="CSE HOD",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=cse.id,
        )
        u_fac1 = User(
            email="fac1@college.edu",
            full_name="Faculty One",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=cse.id,
        )
        u_fac2 = User(
            email="fac2@college.edu",
            full_name="Faculty Two",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=cse.id,
        )
        u_stu = User(
            email="stu1@college.edu",
            full_name="Student One",
            password_hash=hash_password("Pass#2026"),
            college_id=c1_id,
            department_id=cse.id,
        )
        db.add_all([sec_a, sec_b, subj, u_hod, u_fac1, u_fac2, u_stu])
        db.flush()

        fac1 = Faculty(
            college_id=c1_id, user_id=u_fac1.id, department_id=cse.id, employee_code="FAC-1"
        )
        fac2 = Faculty(
            college_id=c1_id, user_id=u_fac2.id, department_id=cse.id, employee_code="FAC-2"
        )
        stu1 = Student(
            college_id=c1_id,
            user_id=u_stu.id,
            department_id=cse.id,
            section_id=sec_a.id,
            roll_number="23CSE01",
        )
        db.add_all([fac1, fac2, stu1])
        db.commit()

        cse_id, ece_id, ay_id = cse.id, ece.id, ay.id
        room1_id, room2_id = rooms[0].id, rooms[1].id
        sec_a_id, sec_b_id, subj_id = sec_a.id, sec_b.id, subj.id
        fac1_id, fac2_id = fac1.id, fac2.id
        u_hod_id, u_fac1_id, u_fac2_id, u_stu_id = u_hod.id, u_fac1.id, u_fac2.id, u_stu.id
        stu1_id = stu1.id

    def _hdr(uid: str, role: RoleName) -> dict[str, str]:
        tok = create_access_token(
            subject=uid, roles=[role.value], college_id=c1_id, department_id=cse_id
        )
        return {"Authorization": f"Bearer {tok}"}

    hod_headers = _hdr(u_hod_id, RoleName.HOD)
    fac1_headers = _hdr(u_fac1_id, RoleName.FACULTY)
    fac2_headers = _hdr(u_fac2_id, RoleName.FACULTY)
    stu_headers = _hdr(u_stu_id, RoleName.STUDENT)

    # CSE HOD cannot create period in ECE (403); Faculty cannot create period (403)
    assert (
        client.post(
            f"/api/v1/timetable/colleges/{c1_id}/periods",
            headers=hod_headers,
            json={
                "department_id": ece_id,
                "period_number": 1,
                "label": "P1",
                "start_time": "09:00:00",
                "end_time": "09:50:00",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/timetable/colleges/{c1_id}/periods",
            headers=fac1_headers,
            json={
                "department_id": cse_id,
                "period_number": 1,
                "label": "P1",
                "start_time": "09:00:00",
                "end_time": "09:50:00",
            },
        ).status_code
        == 403
    )

    p1 = client.post(
        f"/api/v1/timetable/colleges/{c1_id}/periods",
        headers=hod_headers,
        json={
            "department_id": cse_id,
            "period_number": 1,
            "label": "Period 1",
            "start_time": "09:00:00",
            "end_time": "09:50:00",
        },
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]

    ver = client.post(
        f"/api/v1/timetable/colleges/{c1_id}/versions",
        headers=hod_headers,
        json={"department_id": cse_id, "academic_year_id": ay_id, "effective_from": "2026-07-01"},
    )
    assert ver.status_code == 201
    ver_id = ver.json()["id"]

    e1 = client.post(
        f"/api/v1/timetable/colleges/{c1_id}/entries",
        headers=hod_headers,
        json={
            "timetable_version_id": ver_id,
            "day_of_week": 0,
            "period_id": p1_id,
            "section_id": sec_a_id,
            "subject_id": subj_id,
            "faculty_id": fac1_id,
            "classroom_id": room1_id,
        },
    )
    assert e1.status_code == 201
    e1_id = e1.json()["id"]

    # Faculty double-booking conflict (fac1 already teaching sec_a in room1 at P1) -> 409
    fac_conflict = client.post(
        f"/api/v1/timetable/colleges/{c1_id}/entries",
        headers=hod_headers,
        json={
            "timetable_version_id": ver_id,
            "day_of_week": 0,
            "period_id": p1_id,
            "section_id": sec_b_id,
            "subject_id": subj_id,
            "faculty_id": fac1_id,
            "classroom_id": room2_id,
        },
    )
    assert fac_conflict.status_code == 409

    # Classroom double-booking conflict (room1 already occupied) -> 409
    room_conflict = client.post(
        f"/api/v1/timetable/colleges/{c1_id}/entries",
        headers=hod_headers,
        json={
            "timetable_version_id": ver_id,
            "day_of_week": 0,
            "period_id": p1_id,
            "section_id": sec_b_id,
            "subject_id": subj_id,
            "faculty_id": fac2_id,
            "classroom_id": room1_id,
        },
    )
    assert room_conflict.status_code == 409

    # Create a past approved attendance session for e1 assigned to fac1
    with SessionMaker() as db:
        sess = AttendanceSession(
            college_id=c1_id,
            timetable_entry_id=e1_id,
            department_id=cse_id,
            section_id=sec_a_id,
            subject_id=subj_id,
            assigned_faculty_id=fac1_id,
            classroom_id=room1_id,
            session_date=date(2026, 12, 15),
            status=AttendanceSessionStatus.APPROVED_BY_FACULTY,
            approved_at=datetime.now(UTC),
        )
        db.add(sess)
        db.flush()
        db.add(
            AttendanceRecord(
                session_id=sess.id,
                student_id=stu1_id,
                ai_status=AttendancePredictionStatus.PRESENT,
                ai_confidence=0.92,
                ai_frames_matched=4,
            )
        )
        db.commit()
        sess_id = sess.id

    # Substitute fac2 into e1 for future sessions: past approved session preserves fac1
    sub_resp = client.patch(
        f"/api/v1/timetable/colleges/{c1_id}/entries/{e1_id}",
        headers=hod_headers,
        json={"faculty_id": fac2_id},
    )
    assert sub_resp.status_code == 200
    assert sub_resp.json()["faculty_id"] == fac2_id

    # Faculty 1 can inspect the session assigned to fac1; Faculty 2 gets 403
    assert (
        client.get(
            f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}", headers=fac1_headers
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/attendance/colleges/{c1_id}/sessions/{sess_id}", headers=fac2_headers
        ).status_code
        == 403
    )

    # Student can view personal attendance but cannot list class sessions
    assert (
        client.get(
            f"/api/v1/attendance/colleges/{c1_id}/sessions", headers=stu_headers
        ).status_code
        == 403
    )
    my_att = client.get(
        f"/api/v1/attendance/colleges/{c1_id}/my-attendance", headers=stu_headers
    )
    assert my_att.status_code == 200
    assert my_att.json()["total_sessions"] == 1
