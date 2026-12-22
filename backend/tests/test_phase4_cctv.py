import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.cctv.service import resolve_camera_stream_config_internal
from app.core.rbac import RoleName
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.cctv import Camera
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def cctv_client():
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


def test_multi_vendor_cctv_and_zero_credential_leakage(cctv_client):
    client, SessionMaker = cctv_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    c1 = client.post(
        "/api/v1/colleges", headers=headers, json={"code": "TECH-1", "name": "Tech College 1"}
    ).json()
    c2 = client.post(
        "/api/v1/colleges", headers=headers, json={"code": "TECH-2", "name": "Tech College 2"}
    ).json()
    c1_id = c1["id"]
    c2_id = c2["id"]

    # Seed department & classrooms via onboarding academics step
    acad = client.post(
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
    assert acad.status_code == 200

    depts = client.get(f"/api/v1/colleges/{c1_id}/departments", headers=headers).json()
    rooms = client.get(f"/api/v1/cctv/colleges/{c1_id}/classrooms", headers=headers).json()
    dept_id = depts[0]["id"]
    room1_id = rooms[0]["id"]
    room2_id = rooms[1]["id"]

    # Register Hikvision NVR with sensitive password
    nvr_secret = "HikNvrSecret#999"
    nvr_resp = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/nvr-dvrs",
        headers=headers,
        json={
            "code": "NVR-BLK-A",
            "name": "Block A Hikvision NVR",
            "manufacturer": "hikvision",
            "channel_count": 16,
            "host": "10.120.0.50",
            "port": 554,
            "username": "nvr_readonly",
            "password": nvr_secret,
        },
    )
    assert nvr_resp.status_code == 201
    nvr_text = nvr_resp.text
    assert nvr_secret not in nvr_text
    assert "10.120.0.50" not in nvr_text
    assert nvr_resp.json()["has_credentials_configured"] is True
    nvr_id = nvr_resp.json()["id"]

    # Register Analog DVR/NVR channel camera + Dahua ONVIF IP camera
    cam_secret = "DahuaCamPass#777"
    cam1 = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": room1_id,
            "nvr_dvr_id": nvr_id,
            "nvr_channel_number": 3,
            "camera_code": "CAM-A101",
            "name": "Classroom A-101 Analog",
            "manufacturer": "analog_dvr",
            "protocol": "rtsp",
            "supports_onvif": False,
            "stream_host": "10.120.0.50",
            "username": "svc_cam",
            "password": cam_secret,
        },
    )
    assert cam1.status_code == 201
    assert cam_secret not in cam1.text
    assert "10.120.0.50" not in cam1.text
    assert cam1.json()["has_stream_credentials"] is True

    # Duplicate NVR channel rejected with 409
    dup_channel = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": room2_id,
            "nvr_dvr_id": nvr_id,
            "nvr_channel_number": 3,
            "camera_code": "CAM-A102-DUP",
            "name": "Duplicate Channel",
            "manufacturer": "hikvision",
            "protocol": "rtsp",
        },
    )
    assert dup_channel.status_code == 409

    # Register Dahua IP ONVIF camera on room 2
    cam2 = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": room2_id,
            "camera_code": "CAM-A102",
            "name": "Classroom A-102 Dahua",
            "manufacturer": "dahua",
            "protocol": "onvif_rtsp",
            "supports_onvif": True,
            "onvif_profile": "Profile S",
            "stream_host": "10.120.0.102",
            "username": "dahua_ro",
            "password": cam_secret,
        },
    )
    assert cam2.status_code == 201
    cam2_id = cam2.json()["id"]

    # Frontend GET /cameras must never contain passwords, usernames, or stream hosts
    listed = client.get(f"/api/v1/cctv/colleges/{c1_id}/cameras", headers=headers)
    assert listed.status_code == 200
    assert cam_secret not in listed.text
    assert "10.120.0.102" not in listed.text
    assert "dahua_ro" not in listed.text

    # Backend-only internal resolver decrypts config cleanly for Streaming / AI engine
    with SessionMaker() as db:
        raw_cam = db.get(Camera, cam2_id)
        assert raw_cam is not None
        assert cam_secret not in (raw_cam.encrypted_stream_config or "")
        resolved = resolve_camera_stream_config_internal(db, camera_id=cam2_id)
        assert resolved["stream_host"] == "10.120.0.102"
        assert resolved["password"] == cam_secret
        assert resolved["manufacturer"] == "dahua"

    # Health check sweep updates statuses and persists logs
    hc = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras/health-check",
        headers=headers,
        json={"simulate_offline_codes": ["CAM-A101"]},
    )
    assert hc.status_code == 200
    by_code = {c["camera_code"]: c for c in hc.json()}
    assert by_code["CAM-A101"]["status"] == "OFFLINE"
    assert by_code["CAM-A102"]["status"] == "ONLINE"

    logs = client.get(
        f"/api/v1/cctv/colleges/{c1_id}/cameras/{cam2_id}/logs", headers=headers
    )
    assert logs.status_code == 200
    assert logs.json()[0]["status"] == "ONLINE"

    # Cross-college and Faculty mutation checks
    eng_c1 = create_access_token(
        subject="eng-1", roles=[RoleName.NETWORK_ENGINEER.value], college_id=c1_id
    )
    assert (
        client.get(
            f"/api/v1/cctv/colleges/{c2_id}/cameras",
            headers={"Authorization": f"Bearer {eng_c1}"},
        ).status_code
        == 403
    )

    fac_c1 = create_access_token(
        subject="fac-1", roles=[RoleName.FACULTY.value], college_id=c1_id
    )
    assert (
        client.post(
            f"/api/v1/cctv/colleges/{c1_id}/cameras/health-check",
            headers={"Authorization": f"Bearer {fac_c1}"},
            json={},
        ).status_code
        == 403
    )
