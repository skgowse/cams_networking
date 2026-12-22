from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cctv.service import (
    _to_camera_read,
    _to_nvr_read,
    create_camera,
    create_nvr_dvr,
    run_camera_health_sweep,
    update_camera,
    update_nvr_dvr,
)
from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    require_roles,
)
from app.db.session import get_db
from app.models.academic import Classroom
from app.models.cctv import Camera, CameraHealthLog, NvrDvrDevice
from app.models.college import College
from app.schemas.cctv import (
    CameraCreate,
    CameraHealthLogRead,
    CameraHealthSweepRequest,
    CameraRead,
    CameraUpdate,
    ClassroomOptionRead,
    NvrDvrCreate,
    NvrDvrRead,
    NvrDvrUpdate,
)

router = APIRouter(prefix="/cctv/colleges/{college_id}", tags=["CCTV & NVR/DVR"])

READ_ROLES = (
    RoleName.SUPER_ADMIN,
    RoleName.COLLEGE_ADMIN,
    RoleName.NETWORK_ENGINEER,
    RoleName.PRINCIPAL,
    RoleName.HOD,
)
WRITE_ROLES = (
    RoleName.SUPER_ADMIN,
    RoleName.COLLEGE_ADMIN,
    RoleName.NETWORK_ENGINEER,
)


def _require_college(db: Session, college_id: str) -> College:
    college = db.get(College, college_id)
    if college is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")
    return college


@router.get("/classrooms", response_model=list[ClassroomOptionRead])
def list_college_classrooms(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    db: Session = Depends(get_db),
) -> list[Classroom]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    stmt = (
        select(Classroom)
        .where(Classroom.college_id == college_id)
        .order_by(Classroom.building, Classroom.room_number)
    )
    if RoleName.HOD in principal.roles and principal.department_id:
        stmt = stmt.where(Classroom.department_id == principal.department_id)
    return list(db.execute(stmt).scalars().all())


@router.get("/nvr-dvrs", response_model=list[NvrDvrRead])
def list_nvr_dvrs(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    db: Session = Depends(get_db),
) -> list[NvrDvrRead]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    rows = (
        db.execute(
            select(NvrDvrDevice)
            .where(NvrDvrDevice.college_id == college_id)
            .order_by(NvrDvrDevice.code)
        )
        .scalars()
        .all()
    )
    return [_to_nvr_read(r) for r in rows]


@router.post("/nvr-dvrs", response_model=NvrDvrRead, status_code=status.HTTP_201_CREATED)
def register_nvr_dvr(
    college_id: str,
    payload: NvrDvrCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NvrDvrRead:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_nvr_dvr(
        db, college_id=college_id, payload=payload, actor_user_id=principal.user_id
    )


@router.patch("/nvr-dvrs/{nvr_id}", response_model=NvrDvrRead)
def patch_nvr_dvr(
    college_id: str,
    nvr_id: str,
    payload: NvrDvrUpdate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NvrDvrRead:
    enforce_college_scope(principal, college_id)
    nvr = db.get(NvrDvrDevice, nvr_id)
    if nvr is None or nvr.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="NVR/DVR not found")
    return update_nvr_dvr(db, nvr=nvr, payload=payload, actor_user_id=principal.user_id)


@router.get("/cameras", response_model=list[CameraRead])
def list_cameras(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    department_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CameraRead]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    stmt = select(Camera).where(Camera.college_id == college_id)
    if RoleName.HOD in principal.roles and principal.department_id:
        stmt = stmt.where(Camera.department_id == principal.department_id)
    elif department_id:
        stmt = stmt.where(Camera.department_id == department_id)
    rows = db.execute(stmt.order_by(Camera.camera_code)).scalars().all()
    return [_to_camera_read(c) for c in rows]


@router.post("/cameras", response_model=CameraRead, status_code=status.HTTP_201_CREATED)
def register_camera(
    college_id: str,
    payload: CameraCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> CameraRead:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_camera(
        db, college_id=college_id, payload=payload, actor_user_id=principal.user_id
    )


@router.patch("/cameras/{camera_id}", response_model=CameraRead)
def patch_camera(
    college_id: str,
    camera_id: str,
    payload: CameraUpdate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> CameraRead:
    enforce_college_scope(principal, college_id)
    cam = db.get(Camera, camera_id)
    if cam is None or cam.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    return update_camera(db, camera=cam, payload=payload, actor_user_id=principal.user_id)


@router.post("/cameras/health-check", response_model=list[CameraRead])
def trigger_camera_health_check(
    college_id: str,
    payload: CameraHealthSweepRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> list[CameraRead]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return run_camera_health_sweep(
        db,
        college_id=college_id,
        camera_id=payload.camera_id,
        simulate_offline_codes=payload.simulate_offline_codes,
    )


@router.get("/cameras/{camera_id}/logs", response_model=list[CameraHealthLogRead])
def get_camera_logs(
    college_id: str,
    camera_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[CameraHealthLog]:
    enforce_college_scope(principal, college_id)
    cam = db.get(Camera, camera_id)
    if cam is None or cam.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    return list(
        db.execute(
            select(CameraHealthLog)
            .where(CameraHealthLog.camera_id == camera_id)
            .order_by(CameraHealthLog.checked_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
