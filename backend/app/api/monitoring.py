from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    require_roles,
)
from app.db.session import get_db
from app.models.college import College
from app.monitoring.service import (
    build_monitoring_overview,
    refresh_all_infrastructure_probes,
)
from app.schemas.monitoring import MonitoringOverviewResponse

router = APIRouter(prefix="/monitoring/colleges/{college_id}", tags=["Monitoring"])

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


class MonitoringSweepRequest(BaseModel):
    simulate_offline_devices: list[str] = Field(default_factory=list)
    simulate_offline_cameras: list[str] = Field(default_factory=list)


@router.get("/overview", response_model=MonitoringOverviewResponse)
def get_monitoring_overview(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    db: Session = Depends(get_db),
) -> MonitoringOverviewResponse:
    enforce_college_scope(principal, college_id)
    if db.get(College, college_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")
    return build_monitoring_overview(db, college_id=college_id)


@router.post("/refresh-probes", response_model=MonitoringOverviewResponse)
def trigger_monitoring_sweep(
    college_id: str,
    payload: MonitoringSweepRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> MonitoringOverviewResponse:
    enforce_college_scope(principal, college_id)
    if db.get(College, college_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")
    return refresh_all_infrastructure_probes(
        db,
        college_id=college_id,
        simulate_offline_devices=payload.simulate_offline_devices,
        simulate_offline_cameras=payload.simulate_offline_cameras,
    )
