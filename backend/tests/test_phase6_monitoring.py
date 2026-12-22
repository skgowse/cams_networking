import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.rbac import RoleName
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def mon_client():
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
        yield client
    app.dependency_overrides.clear()


def test_monitoring_module_has_zero_ai_imports():
    mon_dir = Path(__file__).resolve().parents[1] / "app" / "monitoring"
    for py_file in mon_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("app.ai")
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("app.ai")


def test_monitoring_overview_and_alerts_with_ai_disabled(mon_client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_ENABLED", False)

    login = mon_client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    c1 = mon_client.post(
        "/api/v1/colleges", headers=headers, json={"code": "MON-1", "name": "Monitoring College"}
    ).json()
    c2 = mon_client.post(
        "/api/v1/colleges", headers=headers, json={"code": "MON-2", "name": "Other College"}
    ).json()
    c1_id = c1["id"]
    c2_id = c2["id"]

    mon_client.post(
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
                    "building": "Block D",
                    "floor": "1",
                    "room_number": "D-101",
                }
            ],
        },
    )
    dept_id = mon_client.get(f"/api/v1/colleges/{c1_id}/departments", headers=headers).json()[0][
        "id"
    ]
    room_id = mon_client.get(f"/api/v1/cctv/colleges/{c1_id}/classrooms", headers=headers).json()[
        0
    ]["id"]

    # Register network switch, NVR, and two cameras (Hikvision + Dahua)
    mon_client.post(
        f"/api/v1/network/colleges/{c1_id}/devices",
        headers=headers,
        json={"hostname": "sw-d1", "device_type": "access_switch", "management_ip": "10.50.0.1"},
    )
    mon_client.post(
        f"/api/v1/cctv/colleges/{c1_id}/nvr-dvrs",
        headers=headers,
        json={"code": "NVR-D1", "name": "D1 NVR", "manufacturer": "hikvision", "channel_count": 8},
    )
    cam1 = mon_client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": room_id,
            "camera_code": "CAM-D101",
            "name": "D101 Cam",
            "manufacturer": "hikvision",
            "protocol": "rtsp",
        },
    ).json()
    mon_client.post(
        f"/api/v1/cctv/colleges/{c1_id}/cameras",
        headers=headers,
        json={
            "department_id": dept_id,
            "classroom_id": room_id,
            "camera_code": "CAM-D102",
            "name": "D102 Cam",
            "manufacturer": "dahua",
            "protocol": "onvif_rtsp",
            "supports_onvif": True,
        },
    )
    mon_client.post(
        f"/api/v1/streams/colleges/{c1_id}/sessions",
        headers=headers,
        json={"camera_id": cam1["id"], "consumer_type": "admin_proxy"},
    )

    sweep = mon_client.post(
        f"/api/v1/monitoring/colleges/{c1_id}/refresh-probes",
        headers=headers,
        json={"simulate_offline_cameras": ["CAM-D102"]},
    )
    assert sweep.status_code == 200
    data = sweep.json()
    assert data["ai_independent"] is True
    assert data["ai_subsystem_enabled"] is False
    assert data["network"]["total_devices"] == 1
    assert data["network"]["online"] == 1
    assert data["cctv"]["total_nvrs"] == 1
    assert data["cctv"]["total_cameras"] == 2
    assert data["cctv"]["online_cameras"] == 1
    assert data["cctv"]["offline_cameras"] == 1
    assert data["cctv"]["active_streams"] == 1
    assert len(data["latency_series"]) == 1
    assert {v["manufacturer"]: v["count"] for v in data["vendor_distribution"]} == {
        "dahua": 1,
        "hikvision": 1,
    }
    assert any(
        a["source_type"] == "camera" and a["code_or_host"] == "CAM-D102"
        for a in data["alerts"]
    )

    # Cross-college and Student RBAC checks
    c1_eng = create_access_token(
        subject="eng-1", roles=[RoleName.NETWORK_ENGINEER.value], college_id=c1_id
    )
    assert (
        mon_client.get(
            f"/api/v1/monitoring/colleges/{c2_id}/overview",
            headers={"Authorization": f"Bearer {c1_eng}"},
        ).status_code
        == 403
    )
    stu = create_access_token(subject="stu-1", roles=[RoleName.STUDENT.value], college_id=c1_id)
    assert (
        mon_client.get(
            f"/api/v1/monitoring/colleges/{c1_id}/overview",
            headers={"Authorization": f"Bearer {stu}"},
        ).status_code
        == 403
    )
