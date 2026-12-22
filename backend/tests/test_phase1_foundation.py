from datetime import date

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.cctv.registry import list_supported_vendors
from app.core.rbac import RoleName
from app.core.security import SecretBox, create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AcademicYear,
    Classroom,
    College,
    Department,
    EcapSubmission,
    Faculty,
    Period,
    Section,
    TimetableEntry,
    TimetableVersion,
    User,
)
from app.models.attendance import AttendanceSession
from app.models.enums import EcapSubmissionStatus
from app.networking.monitor import probe_device_simulated
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def isolated_client():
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
            email="admin@college.edu",
            full_name="Root Admin",
            password="RootTestPassword#2026",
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


def test_health_and_architecture_invariants(isolated_client):
    client, _ = isolated_client
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["modules"]["ai_auto_submit_to_ecap"] is False

    arch = client.get("/api/v1/system/architecture-status")
    assert arch.status_code == 200
    inv = arch.json()["architectural_invariants"]
    assert inv["vendor_agnostic_cctv"] is True
    assert inv["frontend_direct_camera_access"] is False
    assert inv["networking_decoupled_from_ai"] is True
    assert inv["ai_can_submit_to_ecap"] is False

    vendors = {v["manufacturer"] for v in list_supported_vendors()}
    assert {"hikvision", "dahua", "generic_onvif", "analog_dvr", "simulated"} <= vendors

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "smartattend_http_requests_total" in metrics.text


def test_auth_login_refresh_and_rbac(isolated_client):
    client, _ = isolated_client
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@college.edu", "password": "WrongPassword123"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@college.edu", "password": "RootTestPassword#2026"},
    )
    assert ok.status_code == 200
    tokens = ok.json()
    assert "super_admin" in tokens["user"]["roles"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "admin@college.edu"

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]

    # Faculty token must be rejected from admin diagnostics
    fac_token = create_access_token(
        subject="fac-1", roles=[RoleName.FACULTY.value], college_id="col-1"
    )
    forbidden = client.get(
        "/api/v1/system/admin-diagnostics",
        headers={"Authorization": f"Bearer {fac_token}"},
    )
    assert forbidden.status_code == 403


def test_secret_encryption_and_independent_networking():
    box = SecretBox(key=Fernet.generate_key().decode())
    rtsp_secret = "rtsp://svc_cam:Pass123!@10.10.20.55:554/Streaming/Channels/102"
    cipher = box.encrypt(rtsp_secret)
    assert cipher != rtsp_secret
    assert "Pass123!" not in cipher
    assert box.decrypt(cipher) == rtsp_secret

    probe = probe_device_simulated("sw-block-a-01")
    assert probe.status.value == "ONLINE"
    assert probe.mode == "simulated"


def test_database_multi_college_and_ecap_approval_constraints(isolated_client):
    _, SessionMaker = isolated_client
    with SessionMaker() as db:
        college = College(code="NIT-DEMO", name="Demo Institute of Technology")
        db.add(college)
        db.flush()

        dept = Department(college_id=college.id, code="CSE", name="Computer Science")
        ay = AcademicYear(
            college_id=college.id,
            code="2026-27",
            label="AY 2026-2027",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 5, 31),
            is_current=True,
        )
        usr = User(
            email="faculty@college.edu",
            full_name="Faculty Member",
            password_hash="hash",
            college_id=college.id,
        )
        db.add_all([dept, ay, usr])
        db.flush()

        # Verify multi-college unique constraint on department code per college
        dup_dept = Department(college_id=college.id, code="CSE", name="Duplicate CSE")
        db.add(dup_dept)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

    with SessionMaker() as db:
        college = College(code="ENG-02", name="Engineering College Two")
        db.add(college)
        db.flush()
        dept = Department(college_id=college.id, code="ECE", name="Electronics")
        ay = AcademicYear(
            college_id=college.id,
            code="2026-27",
            label="AY 2026-2027",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 5, 31),
        )
        usr = User(
            email="ece@college.edu",
            full_name="ECE Faculty",
            password_hash="hash",
            college_id=college.id,
        )
        db.add_all([dept, ay, usr])
        db.flush()

        from datetime import time

        sec = Section(
            college_id=college.id,
            department_id=dept.id,
            academic_year_id=ay.id,
            code="ECE-2A",
            semester=3,
        )
        from app.models import Subject

        subj = Subject(college_id=college.id, department_id=dept.id, code="EC301", name="Signals")
        room = Classroom(
            college_id=college.id,
            department_id=dept.id,
            building="B",
            floor="1",
            room_number="B-101",
        )
        fac = Faculty(
            college_id=college.id,
            user_id=usr.id,
            department_id=dept.id,
            employee_code="EMP-01",
        )
        period = Period(
            college_id=college.id,
            department_id=dept.id,
            period_number=1,
            label="P1",
            start_time=time(9, 0),
            end_time=time(9, 50),
        )
        tt_ver = TimetableVersion(
            college_id=college.id,
            department_id=dept.id,
            academic_year_id=ay.id,
            version_number=1,
            effective_from=date(2026, 7, 1),
            created_by_user_id=usr.id,
        )
        db.add_all([sec, subj, room, fac, period, tt_ver])
        db.flush()

        tt_entry = TimetableEntry(
            college_id=college.id,
            timetable_version_id=tt_ver.id,
            day_of_week=0,
            period_id=period.id,
            section_id=sec.id,
            subject_id=subj.id,
            faculty_id=fac.id,
            classroom_id=room.id,
        )
        db.add(tt_entry)
        db.flush()

        sess = AttendanceSession(
            college_id=college.id,
            timetable_entry_id=tt_entry.id,
            department_id=dept.id,
            section_id=sec.id,
            subject_id=subj.id,
            assigned_faculty_id=fac.id,
            classroom_id=room.id,
            session_date=date(2026, 12, 18),
        )
        db.add(sess)
        db.flush()

        # Cannot insert EcapSubmission without valid AttendanceApproval FK
        bad_ecap = EcapSubmission(
            session_id=sess.id,
            approval_id="missing-approval-id",
            idempotency_key="idem-test",
            adapter_mode="simulated",
            status=EcapSubmissionStatus.PENDING,
            submitted_by_user_id=usr.id,
        )
        db.add(bad_ecap)
        with pytest.raises(IntegrityError):
            db.flush()
