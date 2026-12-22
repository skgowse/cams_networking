import zipfile
from datetime import date, time
from io import BytesIO

import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.rbac import RoleName
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AcademicYear,
    AttendanceSession,
    Camera,
    Department,
    Faculty,
    Period,
    Section,
    TimetableEntry,
)
from app.models.enums import AttendanceSessionStatus
from app.services.bootstrap import ensure_initial_super_admin


@pytest.fixture
def import_client():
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


def _bootstrap_college(client: TestClient, token: str, code: str = "IMP-01") -> tuple[str, dict]:
    col = client.post(
        "/api/v1/colleges",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": f"Import College {code}",
            "code": code,
            "city": "Hyderabad",
            "state": "Telangana",
        },
    )
    assert col.status_code == 201
    college_id = col.json()["id"]
    return college_id, col.json()


def _to_xlsx_bytes(rows: list[dict], sheet_name: str = "Data") -> bytes:
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(writer, index=False, sheet_name=sheet_name)
    return buf.getvalue()


def test_file_security_formula_and_spoofing_blocked(import_client):
    client, _ = import_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    college_id, _ = _bootstrap_college(client, login.json()["access_token"], "SEC-IMP")

    # 1. Spoofed .xlsx magic bytes (actually plain text)
    spoof = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "departments", "duplicate_strategy": "skip"},
        files={"file": ("fake.xlsx", b"not-a-zip-archive", "application/octet-stream")},
    )
    assert spoof.status_code == 400

    # 2. Macro-enabled / vbaProject.bin inside .xlsx zip
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/vbaProject.bin", b"malicious-macro")
    macro = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "departments", "duplicate_strategy": "skip"},
        files={
            "file": (
                "macro.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert macro.status_code == 400

    # 3. Active formula injection in CSV cell
    evil_csv = b"code,name,is_active\nCSE,=CMD|' /C calc'!A0,true\n"
    formula = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "departments", "duplicate_strategy": "skip"},
        files={"file": ("evil.csv", evil_csv, "text/csv")},
    )
    assert formula.status_code == 400


def test_full_import_workflow_custom_mapping_duplicates_conflicts_rollback_and_export(
    import_client,
):
    client, SessionMaker = import_client
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "super@smartattend.edu", "password": "SuperPassword#2026"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    college_id, _ = _bootstrap_college(client, token, "VGN-IMP")
    other_college_id, _ = _bootstrap_college(client, token, "OTH-IMP")

    # Download XLSX template
    tpl = client.get("/api/v1/imports/templates/faculty?file_format=xlsx", headers=headers)
    assert tpl.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(tpl.content))
    assert wb.active is not None
    assert "employee_code" in [c.value for c in wb.active[1]]

    # 1. Import Departments via CSV
    dept_csv = b"code,name,is_active\nCSE,Computer Science,true\nECE,Electronics,true\n"
    up_dept = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "departments", "duplicate_strategy": "skip"},
        files={"file": ("depts.csv", dept_csv, "text/csv")},
    )
    assert up_dept.status_code == 201
    dept_job_id = up_dept.json()["id"]
    val_dept = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{dept_job_id}/validate",
        headers=headers,
        json={
            "column_mapping": up_dept.json()["column_mapping_json"],
            "duplicate_strategy": "skip",
        },
    )
    assert val_dept.status_code == 200
    assert val_dept.json()["create_count"] == 2
    conf_dept = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{dept_job_id}/confirm",
        headers=headers,
        json={"confirm_import": True},
    )
    assert conf_dept.status_code == 200
    assert conf_dept.json()["created_count"] == 2

    # Seed AcademicYear, Section, and Periods for Students + Timetable tests
    with SessionMaker() as db:
        cse = db.execute(
            select(Department).where(Department.college_id == college_id, Department.code == "CSE")
        ).scalar_one()
        ay = AcademicYear(
            college_id=college_id,
            code="2025-26",
            label="AY 2025-26",
            start_date=date(2025, 7, 1),
            end_date=date(2026, 6, 30),
            is_current=True,
        )
        db.add(ay)
        db.flush()
        db.add(
            Section(
                college_id=college_id,
                department_id=cse.id,
                academic_year_id=ay.id,
                code="CSE-A",
                semester=5,
            )
        )
        db.add(
            Section(
                college_id=college_id,
                department_id=cse.id,
                academic_year_id=ay.id,
                code="CSE-B",
                semester=5,
            )
        )
        db.add(
            Period(
                college_id=college_id,
                department_id=cse.id,
                period_number=1,
                label="P1",
                start_time=time(9, 0),
                end_time=time(9, 50),
            )
        )
        db.add(
            Period(
                college_id=college_id,
                department_id=cse.id,
                period_number=2,
                label="P2",
                start_time=time(9, 50),
                end_time=time(10, 40),
            )
        )
        db.commit()

    # 2. Import Faculty using NON-STANDARD custom headers + save college mapping profile
    # Row 1 valid, Row 2 valid, Row 3 bad email + missing FK department
    fac_xlsx = _to_xlsx_bytes(
        [
            {
                "Staff Code": "FAC01",
                "Teacher Name": "Dr. Rao",
                "Official Mail": "rao@vgn.edu",
                "Branch": "CSE",
                "Title": "Professor",
            },
            {
                "Staff Code": "FAC02",
                "Teacher Name": "Ms. Priya",
                "Official Mail": "priya@vgn.edu",
                "Branch": "CSE",
                "Title": "Assistant Professor",
            },
            {
                "Staff Code": "FAC03",
                "Teacher Name": "Bad User",
                "Official Mail": "not-an-email",
                "Branch": "UNKNOWN",
                "Title": "Lecturer",
            },
        ]
    )
    up_fac = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "faculty", "duplicate_strategy": "skip"},
        files={
            "file": (
                "faculty.xlsx",
                fac_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_fac.status_code == 201
    fac_job_id = up_fac.json()["id"]

    custom_map = {
        "Staff Code": "employee_code",
        "Teacher Name": "full_name",
        "Official Mail": "email",
        "Branch": "department_code",
        "Title": "designation",
    }
    val_fac = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{fac_job_id}/validate",
        headers=headers,
        json={
            "column_mapping": custom_map,
            "duplicate_strategy": "skip",
            "save_profile_name": "Vignan ERP Staff Format",
            "set_as_default": True,
        },
    )
    assert val_fac.status_code == 200
    assert val_fac.json()["create_count"] == 2
    assert val_fac.json()["invalid_rows"] == 1

    # Verify Error Report CSV download
    err_dl = client.get(
        f"/api/v1/imports/colleges/{college_id}/jobs/{fac_job_id}/errors/download?file_format=csv",
        headers=headers,
    )
    assert err_dl.status_code == 200
    assert "not-an-email" in err_dl.text

    # Confirm valid Faculty records
    conf_fac = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{fac_job_id}/confirm",
        headers=headers,
        json={"confirm_import": True},
    )
    assert conf_fac.status_code == 200
    assert conf_fac.json()["created_count"] == 2
    assert conf_fac.json()["failed_count"] == 1

    # 3. Verify saved default college mapping auto-applies + Duplicate strategies
    dup_xlsx = _to_xlsx_bytes(
        [
            {
                "Staff Code": "FAC01",
                "Teacher Name": "Dr. Rao Updated",
                "Official Mail": "rao@vgn.edu",
                "Branch": "CSE",
                "Title": "Dean",
            }
        ]
    )
    up_dup = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "faculty", "duplicate_strategy": "reject"},
        files={
            "file": (
                "dup.xlsx",
                dup_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_dup.status_code == 201
    # Saved profile auto-mapped "Official Mail" -> "email" & "Title" -> "designation"
    assert up_dup.json()["column_mapping_json"]["Official Mail"] == "email"
    dup_job_id = up_dup.json()["id"]

    # Reject strategy -> invalid
    val_reject = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{dup_job_id}/validate",
        headers=headers,
        json={
            "column_mapping": up_dup.json()["column_mapping_json"],
            "duplicate_strategy": "reject",
        },
    )
    assert val_reject.json()["invalid_rows"] == 1

    # Update strategy -> planned update + executes + safely rolls back update
    val_upd = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{dup_job_id}/validate",
        headers=headers,
        json={
            "column_mapping": up_dup.json()["column_mapping_json"],
            "duplicate_strategy": "update",
        },
    )
    assert val_upd.json()["update_count"] == 1
    conf_upd = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{dup_job_id}/confirm",
        headers=headers,
        json={"confirm_import": True, "duplicate_strategy": "update"},
    )
    assert conf_upd.json()["updated_count"] == 1

    with SessionMaker() as db:
        fac1 = db.execute(
            select(Faculty).where(
                Faculty.college_id == college_id, Faculty.employee_code == "FAC01"
            )
        ).scalar_one()
        assert fac1.designation == "Dean"

    # Rollback ONLY the update job -> designation reverts to "Professor"
    rb_upd = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{dup_job_id}/rollback",
        headers=headers,
    )
    assert rb_upd.status_code == 200
    assert rb_upd.json()["restored_updated"] == 1
    with SessionMaker() as db:
        fac1 = db.execute(
            select(Faculty).where(
                Faculty.college_id == college_id, Faculty.employee_code == "FAC01"
            )
        ).scalar_one()
        assert fac1.designation == "Professor"

    # 4. Import Students, Classrooms, Subjects, NVR, Cameras, and Timetable + Conflict detection
    stu_csv = (
        b"roll_number,full_name,email,department_code,academic_year_code,section_code\n"
        b"23CS01,Arjun,arjun@vgn.edu,CSE,2025-26,CSE-A\n"
        b"23CS02,Meera,meera@vgn.edu,CSE,2025-26,MISSING-SEC\n"
    )
    up_stu = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "students", "duplicate_strategy": "skip"},
        files={"file": ("students.csv", stu_csv, "text/csv")},
    )
    stu_job_id = up_stu.json()["id"]
    val_stu = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{stu_job_id}/validate",
        headers=headers,
        json={"column_mapping": up_stu.json()["column_mapping_json"], "duplicate_strategy": "skip"},
    )
    assert val_stu.json()["create_count"] == 1
    assert val_stu.json()["invalid_rows"] == 1
    assert (
        client.post(
            f"/api/v1/imports/colleges/{college_id}/jobs/{stu_job_id}/confirm",
            headers=headers,
            json={"confirm_import": True},
        ).json()["created_count"]
        == 1
    )

    # Import Classrooms & Subjects
    for cat, csv_bytes in [
        (
            "classrooms",
            b"department_code,building,floor,room_number,capacity,is_lab\nCSE,Main,2,201,60,false\nCSE,Main,2,202,60,false\n",
        ),
        (
            "subjects",
            b"department_code,code,name,credits\nCSE,CS101,Algorithms,4\nCSE,CS102,Databases,4\n",
        ),
        ("nvr_dvrs", b"code,name,manufacturer,channel_count\nNVR01,Main Recorder,hikvision,16\n"),
    ]:
        u = client.post(
            f"/api/v1/imports/colleges/{college_id}/upload",
            headers=headers,
            data={"category": cat, "duplicate_strategy": "skip"},
            files={"file": (f"{cat}.csv", csv_bytes, "text/csv")},
        )
        jid = u.json()["id"]
        assert (
            client.post(
                f"/api/v1/imports/colleges/{college_id}/jobs/{jid}/validate",
                headers=headers,
                json={
                    "column_mapping": u.json()["column_mapping_json"],
                    "duplicate_strategy": "skip",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/imports/colleges/{college_id}/jobs/{jid}/confirm",
                headers=headers,
                json={"confirm_import": True},
            ).status_code
            == 200
        )

    # Cameras: Channel 1 valid, Channel 1 duplicate rejected
    cam_csv = (
        b"camera_code,name,department_code,building,room_number,manufacturer,protocol,nvr_code,nvr_channel_number\n"
        b"CAM201,Room 201 Cam,CSE,Main,201,hikvision,onvif_rtsp,NVR01,1\n"
        b"CAM202,Room 202 DupCh,CSE,Main,202,dahua,rtsp,NVR01,1\n"
    )
    up_cam = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "cameras", "duplicate_strategy": "skip"},
        files={"file": ("cams.csv", cam_csv, "text/csv")},
    )
    cam_jid = up_cam.json()["id"]
    val_cam = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{cam_jid}/validate",
        headers=headers,
        json={"column_mapping": up_cam.json()["column_mapping_json"], "duplicate_strategy": "skip"},
    )
    assert val_cam.json()["create_count"] == 1
    assert val_cam.json()["invalid_rows"] == 1
    assert (
        client.post(
            f"/api/v1/imports/colleges/{college_id}/jobs/{cam_jid}/confirm",
            headers=headers,
            json={"confirm_import": True},
        ).json()["created_count"]
        == 1
    )

    # Timetable: Row 1 valid; Row 2 faculty conflict; Row 3 classroom conflict
    tt_csv = (
        b"department_code,academic_year_code,day_of_week,period_number,section_code,subject_code,employee_code,building,room_number\n"
        b"CSE,2025-26,Monday,1,CSE-A,CS101,FAC01,Main,201\n"
        b"CSE,2025-26,Monday,1,CSE-B,CS102,FAC01,Main,202\n"
        b"CSE,2025-26,Monday,1,CSE-B,CS102,FAC02,Main,201\n"
        b"CSE,2025-26,Monday,2,CSE-A,CS102,FAC02,Main,202\n"
    )
    up_tt = client.post(
        f"/api/v1/imports/colleges/{college_id}/upload",
        headers=headers,
        data={"category": "timetable", "duplicate_strategy": "skip"},
        files={"file": ("tt.csv", tt_csv, "text/csv")},
    )
    tt_jid = up_tt.json()["id"]
    val_tt = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{tt_jid}/validate",
        headers=headers,
        json={"column_mapping": up_tt.json()["column_mapping_json"], "duplicate_strategy": "skip"},
    )
    assert val_tt.json()["create_count"] == 2
    assert val_tt.json()["invalid_rows"] == 2
    assert all(e["error_code"] == "TIMETABLE_CONFLICT" for e in val_tt.json()["errors"])
    assert (
        client.post(
            f"/api/v1/imports/colleges/{college_id}/jobs/{tt_jid}/confirm",
            headers=headers,
            json={"confirm_import": True},
        ).json()["created_count"]
        == 2
    )

    # 5. Rollback Timetable job blocked once an AttendanceSession references it
    with SessionMaker() as db:
        entries = (
            db.execute(select(TimetableEntry).where(TimetableEntry.college_id == college_id))
            .scalars()
            .all()
        )
        assert len(entries) == 2
        first_entry = entries[0]
        db.add(
            AttendanceSession(
                college_id=college_id,
                timetable_entry_id=first_entry.id,
                department_id=first_entry.section_id
                and db.get(Section, first_entry.section_id).department_id,
                section_id=first_entry.section_id,
                subject_id=first_entry.subject_id,
                assigned_faculty_id=first_entry.faculty_id,
                classroom_id=first_entry.classroom_id,
                session_date=date.today(),
                status=AttendanceSessionStatus.GENERATED,
            )
        )
        db.commit()

    blocked_rb = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{tt_jid}/rollback",
        headers=headers,
    )
    assert blocked_rb.status_code == 409

    # Rollback Camera job cleanly (no attendance session dependency) -> Camera removed
    cam_rb = client.post(
        f"/api/v1/imports/colleges/{college_id}/jobs/{cam_jid}/rollback",
        headers=headers,
    )
    assert cam_rb.status_code == 200
    assert cam_rb.json()["reverted_created"] == 1
    with SessionMaker() as db:
        assert (
            db.execute(select(Camera).where(Camera.college_id == college_id)).scalars().all() == []
        )

    # 6. Export Data (CSV + XLSX) and confirm no secret leakage
    exp_csv = client.get(
        f"/api/v1/imports/colleges/{college_id}/export/faculty?file_format=csv",
        headers=headers,
    )
    assert exp_csv.status_code == 200
    assert "FAC01" in exp_csv.text
    assert "password_hash" not in exp_csv.text

    # 7. Cross-college tenant isolation
    other_admin = create_access_token(
        "other-admin",
        [RoleName.COLLEGE_ADMIN.value],
        college_id=other_college_id,
    )
    assert (
        client.get(
            f"/api/v1/imports/colleges/{college_id}/history",
            headers={"Authorization": f"Bearer {other_admin}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/imports/colleges/{college_id}/export/students",
            headers={"Authorization": f"Bearer {other_admin}"},
        ).status_code
        == 403
    )
