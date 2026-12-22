from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    require_roles,
)
from app.db.session import get_db
from app.models.college import College
from app.models.networking import (
    NetworkDevice,
    NetworkHealthLog,
    NetworkLink,
    NetworkSite,
    NetworkVlan,
)
from app.networking.service import (
    build_topology_graph,
    create_device,
    create_link,
    create_site,
    create_vlan,
    run_network_probe_sweep,
    update_device,
)
from app.schemas.networking import (
    NetworkDeviceCreate,
    NetworkDeviceRead,
    NetworkDeviceUpdate,
    NetworkHealthLogRead,
    NetworkLinkCreate,
    NetworkLinkRead,
    NetworkProbeRequest,
    NetworkSiteCreate,
    NetworkSiteRead,
    NetworkTopologyGraph,
    NetworkVlanCreate,
    NetworkVlanRead,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/network/colleges/{college_id}", tags=["Network & Topology"])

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


@router.get("/topology", response_model=NetworkTopologyGraph)
def get_topology(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    db: Session = Depends(get_db),
) -> NetworkTopologyGraph:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return build_topology_graph(db, college_id=college_id)


@router.get("/sites", response_model=list[NetworkSiteRead])
def list_sites(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    db: Session = Depends(get_db),
) -> list[NetworkSite]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return list(
        db.execute(
            select(NetworkSite)
            .where(NetworkSite.college_id == college_id)
            .order_by(NetworkSite.code)
        )
        .scalars()
        .all()
    )


@router.post("/sites", response_model=NetworkSiteRead, status_code=status.HTTP_201_CREATED)
def add_site(
    college_id: str,
    payload: NetworkSiteCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NetworkSite:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_site(db, college_id=college_id, payload=payload, actor_user_id=principal.user_id)


@router.get("/vlans", response_model=list[NetworkVlanRead])
def list_vlans(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    db: Session = Depends(get_db),
) -> list[NetworkVlan]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return list(
        db.execute(
            select(NetworkVlan)
            .where(NetworkVlan.college_id == college_id)
            .order_by(NetworkVlan.vlan_tag)
        )
        .scalars()
        .all()
    )


@router.post("/vlans", response_model=NetworkVlanRead, status_code=status.HTTP_201_CREATED)
def add_vlan(
    college_id: str,
    payload: NetworkVlanCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NetworkVlan:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_vlan(db, college_id=college_id, payload=payload, actor_user_id=principal.user_id)


@router.get("/devices", response_model=list[NetworkDeviceRead])
def list_devices(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    db: Session = Depends(get_db),
) -> list[NetworkDeviceRead]:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return build_topology_graph(db, college_id=college_id).devices


@router.post("/devices", response_model=NetworkDeviceRead, status_code=status.HTTP_201_CREATED)
def add_device(
    college_id: str,
    payload: NetworkDeviceCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NetworkDevice:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_device(
        db, college_id=college_id, payload=payload, actor_user_id=principal.user_id
    )


@router.patch("/devices/{device_id}", response_model=NetworkDeviceRead)
def patch_device(
    college_id: str,
    device_id: str,
    payload: NetworkDeviceUpdate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NetworkDevice:
    enforce_college_scope(principal, college_id)
    device = db.get(NetworkDevice, device_id)
    if device is None or device.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    return update_device(db, device=device, payload=payload, actor_user_id=principal.user_id)


@router.get("/devices/{device_id}/logs", response_model=list[NetworkHealthLogRead])
def get_device_logs(
    college_id: str,
    device_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*READ_ROLES))],
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[NetworkHealthLog]:
    enforce_college_scope(principal, college_id)
    device = db.get(NetworkDevice, device_id)
    if device is None or device.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    return list(
        db.execute(
            select(NetworkHealthLog)
            .where(NetworkHealthLog.device_id == device_id)
            .order_by(NetworkHealthLog.checked_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )


@router.post("/links", response_model=NetworkLinkRead, status_code=status.HTTP_201_CREATED)
def add_link(
    college_id: str,
    payload: NetworkLinkCreate,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NetworkLink:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return create_link(db, college_id=college_id, payload=payload, actor_user_id=principal.user_id)


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_link(
    college_id: str,
    link_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> None:
    enforce_college_scope(principal, college_id)
    link = db.get(NetworkLink, link_id)
    if link is None or link.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found")
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        college_id=college_id,
        action="network.link.deleted",
        resource_type="network_link",
        resource_id=link.id,
    )
    db.delete(link)
    db.commit()


@router.post("/probe", response_model=NetworkTopologyGraph)
def trigger_probe(
    college_id: str,
    payload: NetworkProbeRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*WRITE_ROLES))],
    db: Session = Depends(get_db),
) -> NetworkTopologyGraph:
    enforce_college_scope(principal, college_id)
    _require_college(db, college_id)
    return run_network_probe_sweep(
        db,
        college_id=college_id,
        device_id=payload.device_id,
        simulate_offline_hostnames=payload.simulate_offline_hostnames,
    )
