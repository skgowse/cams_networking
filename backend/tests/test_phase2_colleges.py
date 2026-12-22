import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.operations import AuditLog
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def client_and_db():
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
            full_name="Platform Super Admin",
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


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_multi_college_onboarding_wizard_and_isolation(client_and_db):
    client, SessionMaker = client_and_db
    super_token = _login(client, "super@smartattend.edu", "SuperPassword#2026")
    super_headers = {"Authorization": f"Bearer {super_token}"}

    # Step 1: Register College A and College B
    c1 = client.post(
        "/api/v1/colleges",
        headers=super_headers,
        json={
            "code": "NIT-A",
            "name": "National Institute of Tech A",
            "city": "Bengaluru",
            "state": "Karnataka",
            "ecap_portal_type": "simulated",
        },
    )
    assert c1.status_code == 201
    c1_data = c1.json()
    assert c1_data["progress_percent"] == 20
    assert c1_data["onboarding_completed"] is False

    # Duplicate college code rejected
    dup = client.post(
        "/api/v1/colleges",
        headers=super_headers,
        json={"code": "NIT-A", "name": "Duplicate College"},
    )
    assert dup.status_code == 409

    c2 = client.post(
        "/api/v1/colleges",
        headers=super_headers,
        json={"code": "IIIT-B", "name": "IIIT Campus B", "city": "Hyderabad"},
    )
    assert c2.status_code == 201
    c2_id = c2.json()["id"]
    c1_id = c1_data["id"]

    # Step 2: Provision College Admin for College A
    step2 = client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/admin",
        headers=super_headers,
        json={
            "email": "admin.nita@college.edu",
            "full_name": "NIT-A Admin",
            "password": "AdminNitA#2026",
        },
    )
    assert step2.status_code == 200
    assert step2.json()["progress_percent"] == 40

    # Log in as College A Admin and continue wizard on College A
    c1_admin_token = _login(client, "admin.nita@college.edu", "AdminNitA#2026")
    c1_headers = {"Authorization": f"Bearer {c1_admin_token}"}

    # College A Admin sees ONLY College A in list, and is blocked (403) from College B
    listed = client.get("/api/v1/colleges", headers=c1_headers)
    assert listed.status_code == 200
    assert [c["id"] for c in listed.json()] == [c1_id]
    assert client.get(f"/api/v1/colleges/{c2_id}", headers=c1_headers).status_code == 403
    assert (
        client.post(
            "/api/v1/colleges",
            headers=c1_headers,
            json={"code": "ROGUE", "name": "Rogue College"},
        ).status_code
        == 403
    )

    # Step 3: Academic setup on College A (invalid dates fail with 422)
    bad_dates = client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/academics",
        headers=c1_headers,
        json={
            "academic_year_code": "2026-27",
            "academic_year_label": "AY 2026-2027",
            "start_date": "2027-05-01",
            "end_date": "2026-07-01",
            "departments": [{"code": "CSE", "name": "Computer Science"}],
        },
    )
    assert bad_dates.status_code == 422

    step3 = client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/academics",
        headers=c1_headers,
        json={
            "academic_year_code": "2026-27",
            "academic_year_label": "AY 2026-2027",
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
                    "floor": "2",
                    "room_number": "A-201",
                    "capacity": 64,
                }
            ],
        },
    )
    assert step3.status_code == 200
    assert step3.json()["progress_percent"] == 60

    # Step 4: Network & Vendor-Agnostic CCTV policy
    step4 = client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/infrastructure",
        headers=c1_headers,
        json={
            "site_code": "MAIN-CAMPUS",
            "site_name": "Main Academic Campus",
            "building": "Block A",
            "cctv_vlan_tag": 120,
            "cctv_vlan_name": "VLAN_CCTV_BLOCK_A",
            "subnet_cidr": "10.120.0.0/24",
            "default_cctv_vendor": "hikvision",
        },
    )
    assert step4.status_code == 200
    assert step4.json()["progress_percent"] == 80

    # Step 5: Must confirm governance invariant
    unconfirmed = client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/complete",
        headers=c1_headers,
        json={
            "ecap_portal_type": "simulated",
            "confirm_faculty_approval_governance": False,
        },
    )
    assert unconfirmed.status_code == 422

    step5 = client.post(
        f"/api/v1/colleges/{c1_id}/onboarding/complete",
        headers=c1_headers,
        json={
            "ecap_portal_type": "simulated",
            "confirm_faculty_approval_governance": True,
        },
    )
    assert step5.status_code == 200
    assert step5.json()["onboarding_completed"] is True
    assert step5.json()["progress_percent"] == 100

    # Inspect summary counts for College A
    summary = client.get(f"/api/v1/colleges/{c1_id}", headers=c1_headers)
    assert summary.status_code == 200
    s_data = summary.json()
    assert s_data["departments_count"] == 2
    assert s_data["academic_years_count"] == 1
    assert s_data["classrooms_count"] == 1
    assert s_data["network_sites_count"] == 1
    assert s_data["network_vlans_count"] == 1
    assert s_data["users_count"] == 1

    # Verify audit trail captured onboarding actions
    with SessionMaker() as db:
        actions = {
            row.action
            for row in db.execute(select(AuditLog).where(AuditLog.college_id == c1_id))
            .scalars()
            .all()
        }
        assert {
            "college.created",
            "college.onboarding.admin_provisioned",
            "college.onboarding.academics_configured",
            "college.onboarding.infrastructure_configured",
            "college.onboarding.completed",
        } <= actions
