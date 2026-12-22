import os
import tempfile
from datetime import date, time

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.rbac import RoleName
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AcademicYear,
    Camera,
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
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def video_client():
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


def _make_sample_avi_bytes(frame_count: int = 10) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".avi", delete=False) as tmp:
        path = tmp.name
    try:
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        writer = cv2.VideoWriter(path, fourcc, 10.0, (320, 240))
        for idx in range(frame_count):
            img = np.full((240, 320, 3), 180, dtype=np.uint8)
            cv2.putText(
                img,
                f"Frame {idx}",
                (40, 120),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (20, 40, 200),
                2,
            )
            writer.write(img)
        writer.release()
        with open(path, "rb") as f:
            return f.read()
    finally:
        if os.path.exists(path):
            os.remove(path)


def test_cctv_video_upload_dry_run_session_generation_and_security(video_client):
    client, SessionMaker = video_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    col = client.post(
        "/api/v1/colleges",
        headers=headers,
        json={"name": "Video Test College", "code": "VTC-01", "city": "Vizag", "state": "AP"},
    )
    assert col.status_code == 201
    college_id = col.json()["id"]

    # 1. Reject invalid extension and corrupted bytes
    bad_ext = client.post(
        f"/api/v1/ai/colleges/{college_id}/test-video",
        headers=headers,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    bad_video = client.post(
        f"/api/v1/ai/colleges/{college_id}/test-video",
        headers=headers,
        files={"file": ("broken.mp4", b"not-a-real-video", "video/mp4")},
    )
    assert bad_video.status_code == 400

    # 2. Valid dry-run video analysis with tiled zoom & ROI filtering
    avi_bytes = _make_sample_avi_bytes(10)
    dry_res = client.post(
        f"/api/v1/ai/colleges/{college_id}/test-video",
        headers=headers,
        data={
            "sample_count": "4",
            "dry_run": "true",
            "tile_grid": "2x2",
            "roi_top_pct": "0.28",
        },
        files={"file": ("classroom_sample.avi", avi_bytes, "video/x-msvideo")},
    )
    assert dry_res.status_code == 200
    body = dry_res.json()
    assert body["width"] == 320
    assert body["height"] == 240
    assert "tiled_2x2" in body["detector_backend"]
    assert len(body["sampled_frames"]) == 4
    assert all(
        f["preview_data_url"].startswith("data:image/jpeg;base64,") for f in body["sampled_frames"]
    )
    assert body["generated_session"] is None

    # Invalid tile_grid returns 422
    bad_grid = client.post(
        f"/api/v1/ai/colleges/{college_id}/test-video",
        headers=headers,
        data={"sample_count": "2", "dry_run": "true", "tile_grid": "9x9"},
        files={"file": ("classroom_sample.avi", avi_bytes, "video/x-msvideo")},
    )
    assert bad_grid.status_code == 422

    # 3. Full end-to-end attendance candidate generation (dry_run=false)
    with SessionMaker() as db:
        dept = Department(college_id=college_id, code="CSE", name="Computer Science")
        ay = AcademicYear(
            college_id=college_id,
            code="2025-26",
            label="AY 2025-26",
            start_date=date(2025, 7, 1),
            end_date=date(2026, 6, 30),
            is_current=True,
        )
        db.add_all([dept, ay])
        db.flush()
        sec = Section(
            college_id=college_id,
            department_id=dept.id,
            academic_year_id=ay.id,
            code="CSE-A",
            semester=5,
        )
        sub = Subject(college_id=college_id, department_id=dept.id, code="CS101", name="AI")
        room = Classroom(
            college_id=college_id,
            department_id=dept.id,
            building="Main",
            floor="1",
            room_number="101",
        )
        period = Period(
            college_id=college_id,
            department_id=dept.id,
            period_number=1,
            label="P1",
            start_time=time(9, 0),
            end_time=time(9, 50),
        )
        fac_u = User(
            email="fac@vtc.edu",
            full_name="Prof VTC",
            password_hash=hash_password("Pass#2026"),
            college_id=college_id,
            department_id=dept.id,
        )
        stu_u = User(
            email="stu@vtc.edu",
            full_name="Student VTC",
            password_hash=hash_password("Pass#2026"),
            college_id=college_id,
            department_id=dept.id,
        )
        db.add_all([sec, sub, room, period, fac_u, stu_u])
        db.flush()
        fac = Faculty(
            college_id=college_id,
            user_id=fac_u.id,
            department_id=dept.id,
            employee_code="FV01",
        )
        stu = Student(
            college_id=college_id,
            user_id=stu_u.id,
            department_id=dept.id,
            section_id=sec.id,
            roll_number="23VT01",
        )
        cam = Camera(
            college_id=college_id,
            department_id=dept.id,
            classroom_id=room.id,
            camera_code="CAM-101",
            name="Room 101 Cam",
        )
        tt_ver = TimetableVersion(
            college_id=college_id,
            department_id=dept.id,
            academic_year_id=ay.id,
            version_number=1,
            effective_from=date(2025, 7, 1),
            is_active=True,
            created_by_user_id=fac_u.id,
        )
        db.add_all([fac, stu, cam, tt_ver])
        db.flush()
        tt_entry = TimetableEntry(
            college_id=college_id,
            timetable_version_id=tt_ver.id,
            day_of_week=1,
            period_id=period.id,
            section_id=sec.id,
            subject_id=sub.id,
            faculty_id=fac.id,
            classroom_id=room.id,
        )
        db.add(tt_entry)
        db.commit()
        cam_id, tt_id = cam.id, tt_entry.id

    gen_res = client.post(
        f"/api/v1/ai/colleges/{college_id}/test-video",
        headers=headers,
        data={
            "sample_count": "3",
            "dry_run": "false",
            "camera_id": cam_id,
            "timetable_entry_id": tt_id,
            "session_date": "2026-12-19",
        },
        files={"file": ("classroom_sample.avi", avi_bytes, "video/x-msvideo")},
    )
    assert gen_res.status_code == 200
    gen_body = gen_res.json()["generated_session"]
    assert gen_body is not None
    assert gen_body["status"] in {"PENDING_VERIFICATION", "NEEDS_REVIEW"}
    assert gen_body["ai_can_submit_to_ecap"] is False
    assert len(gen_body["records"]) == 1

    # 4. Cross-college isolation
    other_token = create_access_token(
        "other-admin", [RoleName.COLLEGE_ADMIN.value], college_id="other-college"
    )
    iso = client.post(
        f"/api/v1/ai/colleges/{college_id}/test-video",
        headers={"Authorization": f"Bearer {other_token}"},
        data={"sample_count": "2", "dry_run": "true"},
        files={"file": ("classroom_sample.avi", avi_bytes, "video/x-msvideo")},
    )
    assert iso.status_code == 403


def test_hungarian_multi_face_temporal_pipeline():
    from datetime import UTC, datetime

    from app.ai.pipeline import (
        FrameObservation,
        TemporalRuleConfig,
        match_frame_hungarian,
        run_temporal_attendance_pipeline,
    )
    from app.models.enums import AttendancePredictionStatus

    stu_a_vec = [1.0, 0.0, 0.0, 0.0]
    stu_b_vec = [0.0, 1.0, 0.0, 0.0]
    enrolled = {"stu-a": [stu_a_vec], "stu-b": [stu_b_vec]}

    assignments = match_frame_hungarian([stu_b_vec, stu_a_vec], enrolled)
    assigned_map = {sid: idx for idx, sid, _ in assignments}
    assert assigned_map == {"stu-a": 1, "stu-b": 0}

    now = datetime.now(UTC)
    obs = [
        FrameObservation(
            frame_index=k,
            captured_at=now,
            brightness_score=0.85,
            blur_score=0.90,
            face_quality_score=0.90,
            face_embeddings=[stu_a_vec, stu_b_vec],
            face_boxes=[{"x": 10, "y": 10, "w": 30, "h": 30}, {"x": 80, "y": 10, "w": 30, "h": 30}],
        )
        for k in range(3)
    ]
    preds = run_temporal_attendance_pipeline(
        roster_student_ids=["stu-a", "stu-b", "stu-c"],
        alternative_verification_ids=set(),
        enrolled_templates=enrolled,
        observations=obs,
        config=TemporalRuleConfig(present_threshold=0.78, min_frames_for_present=3),
    )
    by_id = {p.student_id: p for p in preds}
    assert by_id["stu-a"].ai_status == AttendancePredictionStatus.PRESENT
    assert by_id["stu-b"].ai_status == AttendancePredictionStatus.PRESENT
    assert by_id["stu-c"].ai_status == AttendancePredictionStatus.NEEDS_REVIEW


def test_photo_enrollment_consent_and_face_extraction(video_client, monkeypatch):
    from app.ai.detector import DetectedFace

    client, SessionMaker = video_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    col = client.post(
        "/api/v1/colleges",
        headers=headers,
        json={"name": "Enroll College", "code": "ENR-01", "city": "Vizag", "state": "AP"},
    )
    assert col.status_code == 201
    college_id = col.json()["id"]

    with SessionMaker() as db:
        dept = Department(college_id=college_id, code="CSE", name="CSE")
        ay = AcademicYear(
            college_id=college_id,
            code="2025-26",
            label="AY 2025-26",
            start_date=date(2025, 7, 1),
            end_date=date(2026, 6, 30),
            is_current=True,
        )
        db.add_all([dept, ay])
        db.flush()
        sec = Section(
            college_id=college_id,
            department_id=dept.id,
            academic_year_id=ay.id,
            code="CSE-A",
            semester=5,
        )
        stu_u = User(
            email="enr_stu@enr.edu",
            full_name="Enrolled Student",
            password_hash=hash_password("Pass#2026"),
            college_id=college_id,
            department_id=dept.id,
        )
        db.add_all([sec, stu_u])
        db.flush()
        stu = Student(
            college_id=college_id,
            user_id=stu_u.id,
            department_id=dept.id,
            section_id=sec.id,
            roll_number="23ENR01",
        )
        db.add(stu)
        db.commit()
        student_id = stu.id

    img = np.full((120, 120, 3), 180, dtype=np.uint8)
    ok, jpg = cv2.imencode(".jpg", img)
    assert ok
    jpg_bytes = jpg.tobytes()

    monkeypatch.setattr(
        "app.ai.detector.detect_faces_tiled",
        lambda *_a, **_kw: (
            [DetectedFace(x=20, y=20, w=60, h=60, det_score=0.92, embedding=[0.25] * 128)],
            "mock_yunet_sface",
            (0, 0, 120, 120),
        ),
    )

    # Blocked without GRANTED biometric consent
    no_consent = client.post(
        f"/api/v1/ai/colleges/{college_id}/students/{student_id}/enroll-photo",
        headers=headers,
        files={"file": ("front.jpg", jpg_bytes, "image/jpeg")},
    )
    assert no_consent.status_code == 403

    # Grant consent, then enroll photo
    grant = client.post(
        f"/api/v1/ai/colleges/{college_id}/students/{student_id}/consent",
        headers=headers,
        json={"consent_version": "v1.0", "status": "GRANTED"},
    )
    assert grant.status_code == 200

    enrolled_res = client.post(
        f"/api/v1/ai/colleges/{college_id}/students/{student_id}/enroll-photo",
        headers=headers,
        files={"file": ("front.jpg", jpg_bytes, "image/jpeg")},
    )
    assert enrolled_res.status_code == 201
    assert enrolled_res.json()["student_id"] == student_id
    assert "encrypted_embedding" not in enrolled_res.json()
