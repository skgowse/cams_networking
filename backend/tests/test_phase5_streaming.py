import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.rbac import RoleName
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services.bootstrap import ensure_initial_super_admin
from app.streaming.proxy import sample_frames_for_ai


@pytest.fixture
def stream_client():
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


def test_onvif_discovery_fallback_and_proxied_streaming(stream_client):
    client, SessionMaker = stream_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    c1 = client.post(
        "/api/v1/colleges", headers=headers, json={"code": "STR-1", "name": "Streaming College"}
    ).json()
    c2 = client.post(
        "/api/v1/colleges", headers=headers, json={"code": "STR-2", "name": "Other College"}
    ).json()
    c1_id = c1["id"]
    c2_id = c2["id"]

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
                    "building": "Block C",
                    "floor": "2",
                    "room_number": "C-201",
                },
                {
                    "department_code": "CSE",
                    "building": "Block C",
                    "floor": "2",
                    "room_number": "C-202",
                },
            ],
        },
    )
    dept_id = client.get(f"/api/v1/colleges/{c1_id}/departments", headers=headers).json()[0]["id"]
    rooms = client.get(f"/api/v1/cctv/colleges/{c1_id}/classrooms", headers=headers).json()

    secret_pw = "HikSecret#Stream99"
    cam_onvif = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": rooms[0]["id"],
            "camera_code": "CAM-C201",
            "name": "C201 Hikvision IP",
            "manufacturer": "hikvision",
            "protocol": "onvif_rtsp",
            "supports_onvif": True,
            "onvif_profile": "Profile S",
            "stream_host": "10.199.0.21",
            "username": "cam_ro",
            "password": secret_pw,
        },
    ).json()

    cam_analog = client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": rooms[1]["id"],
            "camera_code": "CAM-C202",
            "name": "C202 Analog DVR Ch4",
            "manufacturer": "analog_dvr",
            "protocol": "rtsp",
            "supports_onvif": False,
            "nvr_channel_number": 4,
            "stream_host": "10.199.0.22",
            "username": "dvr_ro",
            "password": secret_pw,
        },
    ).json()

    # ONVIF discovery handles both ONVIF-capable and Analog fallback cameras
    d1 = client.post(
        f"/api/v1/streams/colleges/{c1_id}/cameras/{cam_onvif['id']}/discover",
        headers=headers,
    )
    assert d1.status_code == 200
    assert d1.json()["onvif_supported"] is True
    assert d1.json()["fallback_used"] is False
    assert secret_pw not in d1.text
    assert "10.199.0.21" not in d1.text

    d2 = client.post(
        f"/api/v1/streams/colleges/{c1_id}/cameras/{cam_analog['id']}/discover",
        headers=headers,
    )
    assert d2.status_code == 200
    assert d2.json()["onvif_supported"] is False
    assert d2.json()["fallback_used"] is True
    assert d2.json()["resolved_transport"] == "dvr_rtsp_channel_4"

    # Open backend-proxied stream session and fetch preview frame
    sess_resp = client.post(
        f"/api/v1/streams/colleges/{c1_id}/sessions",
        headers=headers,
        json={"camera_id": cam_onvif["id"], "consumer_type": "admin_proxy"},
    )
    assert sess_resp.status_code == 201
    sess = sess_resp.json()
    assert sess["direct_camera_access_blocked"] is True
    assert "rtsp://" not in sess_resp.text
    assert secret_pw not in sess_resp.text

    frame = client.get(
        f"/api/v1/streams/colleges/{c1_id}/sessions/{sess['id']}/preview-frame",
        headers=headers,
    )
    assert frame.status_code == 200
    assert frame.json()["proxied_by_backend"] is True
    assert frame.json()["frame_data_uri"].startswith("data:image/svg+xml;base64,")
    assert "10.199.0.21" not in frame.text
    assert secret_pw not in frame.text

    # Internal AI frame sampler works server-side
    with SessionMaker() as db:
        frames = sample_frames_for_ai(db, camera_id=cam_onvif["id"], count=3)
        assert len(frames) == 3
        assert frames[0].camera_code == "CAM-C201"

    # Stop session -> subsequent preview frame returns 409
    stop = client.post(
        f"/api/v1/streams/colleges/{c1_id}/sessions/{sess['id']}/stop",
        headers=headers,
    )
    assert stop.status_code == 200
    assert stop.json()["is_active"] is False

    closed_preview = client.get(
        f"/api/v1/streams/colleges/{c1_id}/sessions/{sess['id']}/preview-frame",
        headers=headers,
    )
    assert closed_preview.status_code == 409

    # RBAC: Faculty & cross-college users cannot open streams
    fac_token = create_access_token(
        subject="fac-1", roles=[RoleName.FACULTY.value], college_id=c1_id
    )
    assert (
        client.post(
            f"/api/v1/streams/colleges/{c1_id}/sessions",
            headers={"Authorization": f"Bearer {fac_token}"},
            json={"camera_id": cam_onvif["id"], "consumer_type": "admin_proxy"},
        ).status_code
        == 403
    )

    eng_c1 = create_access_token(
        subject="eng-1", roles=[RoleName.NETWORK_ENGINEER.value], college_id=c1_id
    )
    assert (
        client.get(
            f"/api/v1/streams/colleges/{c2_id}/sessions",
            headers={"Authorization": f"Bearer {eng_c1}"},
        ).status_code
        == 403
    )
