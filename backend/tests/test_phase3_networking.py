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
def net_client():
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


def test_networking_module_has_zero_ai_imports():
    net_dir = Path(__file__).resolve().parents[1] / "app" / "networking"
    for py_file in net_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("app.ai"), f"Forbidden AI import in {py_file}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("app.ai"), f"Forbidden AI import in {py_file}"


def test_network_topology_and_probes_work_with_ai_disabled(net_client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_ENABLED", False)

    login = net_client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    c1 = net_client.post(
        "/api/v1/colleges", headers=headers, json={"code": "COL-1", "name": "College One"}
    ).json()
    c2 = net_client.post(
        "/api/v1/colleges", headers=headers, json={"code": "COL-2", "name": "College Two"}
    ).json()
    c1_id = c1["id"]
    c2_id = c2["id"]

    site = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/sites",
        headers=headers,
        json={"code": "BLK-A", "name": "Block A Campus", "building": "Block A"},
    )
    assert site.status_code == 201
    site_id = site.json()["id"]

    vlan = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/vlans",
        headers=headers,
        json={
            "site_id": site_id,
            "vlan_tag": 130,
            "name": "CCTV_VLAN_130",
            "subnet_cidr": "10.130.0.0/24",
            "purpose": "cctv",
        },
    )
    assert vlan.status_code == 201
    vlan_id = vlan.json()["id"]

    core = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/devices",
        headers=headers,
        json={
            "site_id": site_id,
            "vlan_id": vlan_id,
            "hostname": "sw-core-01",
            "device_type": "core_switch",
            "vendor": "Cisco",
            "management_ip": "10.130.0.1",
        },
    ).json()
    nvr = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/devices",
        headers=headers,
        json={
            "site_id": site_id,
            "vlan_id": vlan_id,
            "hostname": "nvr-blk-a-01",
            "device_type": "nvr_dvr",
            "vendor": "Hikvision",
            "management_ip": "10.130.0.10",
        },
    ).json()
    ai_node = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/devices",
        headers=headers,
        json={
            "site_id": site_id,
            "hostname": "ai-worker-01",
            "device_type": "ai_worker",
            "vendor": "Ubuntu Server",
            "management_ip": "10.130.1.20",
        },
    ).json()

    # Self-link rejected
    bad_link = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/links",
        headers=headers,
        json={"source_device_id": core["id"], "target_device_id": core["id"]},
    )
    assert bad_link.status_code == 422

    link1 = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/links",
        headers=headers,
        json={
            "source_device_id": core["id"],
            "target_device_id": nvr["id"],
            "source_port": "Gi1/0/1",
            "target_port": "eth0",
            "bandwidth_mbps": 1000,
        },
    )
    assert link1.status_code == 201
    net_client.post(
        f"/api/v1/network/colleges/{c1_id}/links",
        headers=headers,
        json={"source_device_id": core["id"], "target_device_id": ai_node["id"]},
    )

    # Probe sweep with AI disabled and one simulated offline NVR
    probe = net_client.post(
        f"/api/v1/network/colleges/{c1_id}/probe",
        headers=headers,
        json={"simulate_offline_hostnames": ["nvr-blk-a-01"]},
    )
    assert probe.status_code == 200
    topo = probe.json()
    assert topo["summary"]["ai_independent"] is True
    assert topo["summary"]["total_devices"] == 3
    assert topo["summary"]["online_count"] == 2
    assert topo["summary"]["offline_count"] == 1
    assert any(lnk["status"] == "DEGRADED" for lnk in topo["links"])

    logs = net_client.get(
        f"/api/v1/network/colleges/{c1_id}/devices/{nvr['id']}/logs",
        headers=headers,
    )
    assert logs.status_code == 200
    assert logs.json()[0]["status"] == "OFFLINE"

    # Cross-college isolation for College 1 Network Engineer
    c1_eng_token = create_access_token(
        subject="eng-1",
        roles=[RoleName.NETWORK_ENGINEER.value],
        college_id=c1_id,
    )
    assert (
        net_client.get(
            f"/api/v1/network/colleges/{c2_id}/topology",
            headers={"Authorization": f"Bearer {c1_eng_token}"},
        ).status_code
        == 403
    )

    # Faculty cannot mutate network topology
    fac_token = create_access_token(
        subject="fac-1", roles=[RoleName.FACULTY.value], college_id=c1_id
    )
    assert (
        net_client.post(
            f"/api/v1/network/colleges/{c1_id}/probe",
            headers={"Authorization": f"Bearer {fac_token}"},
            json={},
        ).status_code
        == 403
    )
