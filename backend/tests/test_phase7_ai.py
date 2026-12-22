from datetime import date, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import hash_password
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
from app.models.attendance import StudentFaceTemplate
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def ai_client():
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


def test_biometric_consent_temporal_pipeline_and_ai_isolation(ai_client, monkeypatch):
    client, SessionMaker = ai_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    c1 = client.post(
        "/api/v1/colleges", headers=headers, json={"code": "AI-1", "name": "AI Campus"}
    ).json()
    c1_id = c1["id"]

    client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/academics",
        headers=headers,
        json={
            "academic_year_code": "2026-27",
            "academic_year_label": "AY 2026-27",
            "start_date": "2026-07-01",
            "end_date": "2027-05-31",
            "departments": [{"code": "CSE", "name": "Computer Science"}],
            "classrooms": [
                {
                    "department_code": "CSE",
                    "building": "Block E",
                    "floor": "1",
                    "room_number": "E-101",
                }
            ],
        },
    )

    with SessionMaker() as db:
        dept = db.execute(select(Department).where(Department.college_id == c1_id)).scalar_one()
        ay = db.execute(select(AcademicYear).where(AcademicYear.college_id == c1_id)).scalar_one()
        room = db.execute(select(Classroom).where(Classroom.college_id == c1_id)).scalar_one()
        admin_usr = db.execute(select(User)).scalar_one()

        sec = Section(
            college_id=c1_id,
            department_id=dept.id,
            academic_year_id=ay.id,
            code="CSE-4A",
            semester=7,
        )
        subj = Subject(
            college_id=c1_id, department_id=dept.id, code="CS701", name="Computer Vision"
        )
        fac_usr = User(
            email="prof.cv@college.edu",
            full_name="Prof. Vision",
            password_hash=hash_password("ProfPassword#2026"),
            college_id=c1_id,
            department_id=dept.id,
        )
        db.add_all([sec, subj, fac_usr])
        db.flush()

        fac = Faculty(
            college_id=c1_id,
            user_id=fac_usr.id,
            department_id=dept.id,
            employee_code="FAC-701",
        )
        period = Period(
            college_id=c1_id,
            department_id=dept.id,
            period_number=1,
            label="Period 1",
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
        db.add_all([fac, period, tt_ver])
        db.flush()

        tt_entry = TimetableEntry(
            college_id=c1_id,
            timetable_version_id=tt_ver.id,
            day_of_week=0,
            period_id=period.id,
            section_id=sec.id,
            subject_id=subj.id,
            faculty_id=fac.id,
            classroom_id=room.id,
        )
        db.add(tt_entry)

        student_ids: list[str] = []
        for idx in range(1, 5):
            su = User(
                email=f"stu{idx}@college.edu",
                full_name=f"Student {idx}",
                password_hash=hash_password("StuPassword#2026"),
                college_id=c1_id,
                department_id=dept.id,
            )
            db.add(su)
            db.flush()
            st = Student(
                college_id=c1_id,
                user_id=su.id,
                department_id=dept.id,
                section_id=sec.id,
                roll_number=f"23CSE00{idx}",
            )
            db.add(st)
            db.flush()
            student_ids.append(st.id)

        db.commit()
        dept_id = dept.id
        room_id = room.id
        tt_id = tt_entry.id

    cam = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": room_id,
            "camera_code": "CAM-E101",
            "name": "E101 Camera",
            "manufacturer": "hikvision",
            "protocol": "rtsp",
        },
    ).json()

    s1, s2, s3, s4 = student_ids

    # 1. Enrolling template without consent is blocked (403)
    no_consent = client.post(
        f"/api/v1/ai/colleges/{c1_id}/students/{s1}/templates",
        headers=headers,
        json={"embedding": [1.0, 0.0, 0.0, 0.0], "quality_score": 0.92},
    )
    assert no_consent.status_code == 403

    # Grant consent for s1, s2, s3; set s4 to ALTERNATIVE_VERIFICATION
    vectors = {
        s1: [1.0, 0.0, 0.0, 0.0],
        s2: [0.0, 1.0, 0.0, 0.0],
        s3: [0.0, 0.0, 1.0, 0.0],
    }
    for sid, vec in vectors.items():
        c_res = client.post(
            f"/api/v1/ai/colleges/{c1_id}/students/{sid}/consent",
            headers=headers,
            json={"consent_version": "v1.0", "status": "GRANTED"},
        )
        assert c_res.status_code == 200
        t_res = client.post(
            f"/api/v1/ai/colleges/{c1_id}/students/{sid}/templates",
            headers=headers,
            json={"embedding": vec, "quality_score": 0.95},
        )
        assert t_res.status_code == 201
        assert "1.0" not in t_res.text  # Raw embedding never returned

    alt_res = client.post(
        f"/api/v1/ai/colleges/{c1_id}/students/{s4}/consent",
        headers=headers,
        json={"consent_version": "v1.0", "status": "ALTERNATIVE_VERIFICATION"},
    )
    assert alt_res.status_code == 200

    # Verify DB template is encrypted
    with SessionMaker() as db:
        tpl = db.execute(
            select(StudentFaceTemplate).where(StudentFaceTemplate.student_id == s1)
        ).scalar_one()
        assert "[1.0, 0.0" not in tpl.encrypted_embedding

    # 2. Run period inference:
    # - s1 observed in 3 high-quality frames -> PRESENT
    # - s2 observed in ONLY 1 frame -> NEEDS_REVIEW (single-frame rule)
    # - s3 not observed (except 1 blurry low-light frame) -> ABSENT
    # - s4 alternative verification -> NEEDS_REVIEW
    observations = [
        {
            "frame_index": i,
            "brightness_score": 0.85,
            "blur_score": 0.90,
            "face_quality_score": 0.90,
            "probe_embedding": [0.99, 0.05, 0.0, 0.0],
            "bounding_box": {"x": 10, "y": 10, "w": 80, "h": 80},
        }
        for i in range(3)
    ] + [
        {
            "frame_index": 3,
            "brightness_score": 0.82,
            "blur_score": 0.88,
            "face_quality_score": 0.85,
            "probe_embedding": [0.02, 0.98, 0.0, 0.0],
        },
        {
            # Low-light frame for s3 must be filtered by quality gate
            "frame_index": 4,
            "brightness_score": 0.10,
            "blur_score": 0.20,
            "face_quality_score": 0.80,
            "probe_embedding": [0.0, 0.0, 1.0, 0.0],
        },
    ]

    proc = client.post(
        f"/api/v1/ai/colleges/{c1_id}/process-period",
        headers=headers,
        json={
            "timetable_entry_id": tt_id,
            "camera_id": cam["id"],
            "session_date": "2026-12-18",
            "sample_count": 5,
            "observations": observations,
        },
    )
    assert proc.status_code == 200, proc.text
    out = proc.json()
    assert out["ai_can_submit_to_ecap"] is False
    assert out["status"] == "NEEDS_REVIEW"

    by_stu = {r["student_id"]: r for r in out["records"]}
    assert by_stu[s1]["ai_status"] == "PRESENT"
    assert by_stu[s1]["ai_frames_matched"] == 3
    assert by_stu[s1]["faculty_status"] is None
    assert by_stu[s2]["ai_status"] == "NEEDS_REVIEW"
    assert by_stu[s3]["ai_status"] == "ABSENT"
    assert by_stu[s4]["ai_status"] == "NEEDS_REVIEW"

    # 3. Revoking consent deactivates templates
    rev = client.post(
        f"/api/v1/ai/colleges/{c1_id}/students/{s1}/consent",
        headers=headers,
        json={"consent_version": "v1.0", "status": "REVOKED"},
    )
    assert rev.status_code == 200
    with SessionMaker() as db:
        tpl_after = db.execute(
            select(StudentFaceTemplate).where(StudentFaceTemplate.student_id == s1)
        ).scalar_one()
        assert tpl_after.is_active is False

    # 4. Disabling AI returns 503 for AI inference while monitoring remains 200 OK
    monkeypatch.setattr(get_settings(), "AI_ENABLED", False)
    ai_off = client.post(
        f"/api/v1/ai/colleges/{c1_id}/process-period",
        headers=headers,
        json={
            "timetable_entry_id": tt_id,
            "camera_id": cam["id"],
            "session_date": "2026-12-19",
            "observations": [],
        },
    )
    assert ai_off.status_code == 503
    mon_ok = client.get(f"/api/v1/monitoring/colleges/{c1_id}/overview", headers=headers)
    assert mon_ok.status_code == 200

    # 5. Benchmark evaluation endpoint
    eval_res = client.post(
        "/api/v1/ai/evaluate",
        headers=headers,
        json={
            "enrolled_templates": {
                "a": [1.0, 0.0, 0.0, 0.0],
                "b": [0.0, 1.0, 0.0, 0.0],
            },
            "ground_truth_present": ["a"],
            "observations": [
                {
                    "frame_index": i,
                    "brightness_score": 0.9,
                    "blur_score": 0.9,
                    "face_quality_score": 0.9,
                    "probe_embedding": [1.0, 0.0, 0.0, 0.0],
                }
                for i in range(3)
            ],
        },
    )
    assert eval_res.status_code == 200
    metrics = eval_res.json()
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["false_positive_rate"] == 0.0
