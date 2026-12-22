import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, validate_production_settings
from app.core.rate_limit import login_rate_limiter
from app.core.rbac import RoleName
from app.core.security import create_access_token, create_refresh_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def security_client():
    login_rate_limiter.reset_all()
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
    login_rate_limiter.reset_all()


def test_http_security_headers_and_no_store_on_api(security_client):
    client, _ = security_client
    health = client.get("/health/live")
    assert health.status_code == 200
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert health.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert "frame-ancestors 'none'" in health.headers["content-security-policy"]
    assert "x-request-id" in health.headers

    api_res = client.get("/api/v1/system/architecture-status")
    assert api_res.status_code == 200
    assert api_res.headers["cache-control"] == "no-store"


def test_login_rate_limiting_and_jwt_validation(security_client):
    client, _ = security_client
    # Trigger brute-force lockout after configured max attempts (default 10)
    for _ in range(10):
        bad = client.post(
            "/api/v1/auth/login",
            json={"email": "super@smartattend.edu", "password": "WrongPassword#123"},
        )
        assert bad.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "WrongPassword#123"},
    )
    assert locked.status_code == 429
    assert "retry-after" in locked.headers

    # Refresh token must not be accepted as a bearer access token
    refresh_token = create_refresh_token("user-123")
    rejected_refresh = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert rejected_refresh.status_code == 401

    # Tampered token must be rejected cleanly
    tampered = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert tampered.status_code == 401


def test_rbac_privilege_escalation_and_tenant_isolation(security_client):
    client, _ = security_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    assert login.status_code == 200
    super_token = login.json()["access_token"]
    college_res = client.post(
        "/api/v1/colleges",
        headers={"Authorization": f"Bearer {super_token}"},
        json={
            "name": "Security Engineering Institute",
            "code": "SEI-01",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "India",
            "timezone": "Asia/Kolkata",
        },
    )
    assert college_res.status_code == 201
    college_id = college_res.json()["id"]

    student_token = create_access_token(
        "stu-1",
        [RoleName.STUDENT.value],
        college_id=college_id,
        department_id="dept-1",
    )
    student_headers = {"Authorization": f"Bearer {student_token}"}

    # Student cannot access admin diagnostics, college onboarding, CCTV, or timetable mutation
    diag_res = client.get("/api/v1/system/admin-diagnostics", headers=student_headers)
    assert diag_res.status_code == 403
    assert (
        client.post(
            "/api/v1/colleges",
            headers=student_headers,
            json={"name": "Rogue", "code": "ROGUE", "city": "X", "state": "Y"},
        ).status_code
        == 403
    )
    cam_res = client.get(f"/api/v1/cctv/colleges/{college_id}/cameras", headers=student_headers)
    assert cam_res.status_code == 403
    assert (
        client.post(
            f"/api/v1/timetable/colleges/{college_id}/periods",
            headers=student_headers,
            json={
                "department_id": "dept-1",
                "period_number": 1,
                "label": "P1",
                "start_time": "09:00:00",
                "end_time": "09:50:00",
            },
        ).status_code
        == 403
    )
    approve_res = client.post(
        f"/api/v1/attendance/colleges/{college_id}/sessions/fake-session/approve",
        headers=student_headers,
        json={"confirm_approval": True, "decisions": []},
    )
    assert approve_res.status_code == 403

    # Cross-college HOD/Admin access is blocked even on read paths
    other_college_hod = create_access_token(
        "hod-other",
        [RoleName.HOD.value],
        college_id="other-college-id",
        department_id="dept-other",
    )
    assert (
        client.get(
            f"/api/v1/cctv/colleges/{college_id}/cameras",
            headers={"Authorization": f"Bearer {other_college_hod}"},
        ).status_code
        == 403
    )


def test_production_settings_validator():
    unsafe = Settings(
        APP_ENV="production",
        DEBUG=True,
        JWT_SECRET_KEY="CHANGE_ME_TOO_SHORT",
        ENCRYPTION_MASTER_KEY="",
        CORS_ORIGINS=["*"],
        AI_ALLOW_AUTO_SUBMIT_TO_ECAP=True,
    )
    violations = validate_production_settings(unsafe)
    assert len(violations) == 5

    safe = Settings(
        APP_ENV="production",
        DEBUG=False,
        JWT_SECRET_KEY="A" * 48,
        ENCRYPTION_MASTER_KEY=Fernet.generate_key().decode("utf-8"),
        CORS_ORIGINS=["https://smartattend.college.edu"],
        AI_ALLOW_AUTO_SUBMIT_TO_ECAP=False,
    )
    assert validate_production_settings(safe) == []
