from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import DeviceStatus
from app.models.networking import (
    NetworkDevice,
    NetworkHealthLog,
    NetworkLink,
    NetworkSite,
    NetworkVlan,
)
from app.networking.monitor import probe_device_simulated, probe_device_tcp
from app.schemas.networking import (
    NetworkDeviceCreate,
    NetworkDeviceRead,
    NetworkDeviceUpdate,
    NetworkHealthSummary,
    NetworkLinkCreate,
    NetworkLinkRead,
    NetworkSiteCreate,
    NetworkSiteRead,
    NetworkTopologyGraph,
    NetworkVlanCreate,
    NetworkVlanRead,
)
from app.services.audit import record_audit_log


def create_site(
    db: Session, *, college_id: str, payload: NetworkSiteCreate, actor_user_id: str
) -> NetworkSite:
    site = NetworkSite(
        college_id=college_id,
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        building=payload.building.strip() if payload.building else None,
    )
    db.add(site)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Network site code already exists in this college",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="network.site.created",
        resource_type="network_site",
        resource_id=site.id,
        after_state={"code": site.code},
    )
    db.commit()
    db.refresh(site)
    return site


def create_vlan(
    db: Session, *, college_id: str, payload: NetworkVlanCreate, actor_user_id: str
) -> NetworkVlan:
    if payload.site_id:
        site = db.get(NetworkSite, payload.site_id)
        if site is None or site.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Network site does not belong to this college",
            )
    vlan = NetworkVlan(
        college_id=college_id,
        site_id=payload.site_id,
        vlan_tag=payload.vlan_tag,
        name=payload.name.strip(),
        subnet_cidr=payload.subnet_cidr.strip(),
        purpose=payload.purpose.strip(),
    )
    db.add(vlan)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="VLAN tag already exists in this college",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="network.vlan.created",
        resource_type="network_vlan",
        resource_id=vlan.id,
        after_state={"vlan_tag": vlan.vlan_tag, "subnet": vlan.subnet_cidr},
    )
    db.commit()
    db.refresh(vlan)
    return vlan


def create_device(
    db: Session, *, college_id: str, payload: NetworkDeviceCreate, actor_user_id: str
) -> NetworkDevice:
    if payload.site_id:
        site = db.get(NetworkSite, payload.site_id)
        if site is None or site.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Network site does not belong to this college",
            )
    if payload.vlan_id:
        vlan = db.get(NetworkVlan, payload.vlan_id)
        if vlan is None or vlan.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="VLAN does not belong to this college",
            )

    dev = NetworkDevice(
        college_id=college_id,
        site_id=payload.site_id,
        vlan_id=payload.vlan_id,
        hostname=payload.hostname.strip().lower(),
        device_type=payload.device_type,
        vendor=payload.vendor.strip() if payload.vendor else None,
        management_ip=payload.management_ip.strip() if payload.management_ip else None,
        status=payload.status,
    )
    db.add(dev)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Device hostname already exists in this college",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="network.device.created",
        resource_type="network_device",
        resource_id=dev.id,
        after_state={"hostname": dev.hostname, "device_type": dev.device_type.value},
    )
    db.commit()
    db.refresh(dev)
    return dev


def update_device(
    db: Session,
    *,
    device: NetworkDevice,
    payload: NetworkDeviceUpdate,
    actor_user_id: str,
) -> NetworkDevice:
    if payload.site_id is not None:
        if payload.site_id:
            site = db.get(NetworkSite, payload.site_id)
            if site is None or site.college_id != device.college_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Network site does not belong to this college",
                )
        device.site_id = payload.site_id or None
    if payload.vlan_id is not None:
        if payload.vlan_id:
            vlan = db.get(NetworkVlan, payload.vlan_id)
            if vlan is None or vlan.college_id != device.college_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="VLAN does not belong to this college",
                )
        device.vlan_id = payload.vlan_id or None
    if payload.vendor is not None:
        device.vendor = payload.vendor.strip()
    if payload.management_ip is not None:
        device.management_ip = payload.management_ip.strip()
    if payload.status is not None:
        device.status = payload.status

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=device.college_id,
        action="network.device.updated",
        resource_type="network_device",
        resource_id=device.id,
        after_state={"status": device.status.value},
    )
    db.commit()
    db.refresh(device)
    return device


def create_link(
    db: Session, *, college_id: str, payload: NetworkLinkCreate, actor_user_id: str
) -> NetworkLink:
    if payload.source_device_id == payload.target_device_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Source and target network devices must be different",
        )
    src = db.get(NetworkDevice, payload.source_device_id)
    dst = db.get(NetworkDevice, payload.target_device_id)
    if src is None or dst is None or src.college_id != college_id or dst.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both devices must exist within the target college",
        )

    link = NetworkLink(
        college_id=college_id,
        source_device_id=src.id,
        target_device_id=dst.id,
        source_port=payload.source_port,
        target_port=payload.target_port,
        bandwidth_mbps=payload.bandwidth_mbps,
        status=DeviceStatus.ONLINE,
    )
    db.add(link)
    db.flush()

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="network.link.created",
        resource_type="network_link",
        resource_id=link.id,
        after_state={"source": src.hostname, "target": dst.hostname},
    )
    db.commit()
    db.refresh(link)
    return link


def run_network_probe_sweep(
    db: Session,
    *,
    college_id: str,
    device_id: str | None = None,
    simulate_offline_hostnames: list[str] | None = None,
) -> NetworkTopologyGraph:
    settings = get_settings()
    offline_set = {h.strip().lower() for h in (simulate_offline_hostnames or [])}

    stmt = select(NetworkDevice).where(NetworkDevice.college_id == college_id)
    if device_id:
        stmt = stmt.where(NetworkDevice.id == device_id)
    devices = list(db.execute(stmt).scalars().all())
    if device_id and not devices:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Network device not found"
        )

    for dev in devices:
        if settings.NETWORK_MONITOR_MODE == "icmp_tcp":
            res = probe_device_tcp(dev.hostname, dev.management_ip)
        else:
            res = probe_device_simulated(
                dev.hostname, force_offline=(dev.hostname.lower() in offline_set)
            )
        dev.status = res.status
        if res.status == DeviceStatus.ONLINE:
            dev.last_seen_at = res.checked_at
        db.add(
            NetworkHealthLog(
                device_id=dev.id,
                status=res.status,
                latency_ms=res.latency_ms,
                packet_loss_pct=res.packet_loss_pct,
                detail=res.detail,
                checked_at=res.checked_at,
            )
        )

    # Update link status based on endpoint status
    all_devs = {
        d.id: d
        for d in db.execute(select(NetworkDevice).where(NetworkDevice.college_id == college_id))
        .scalars()
        .all()
    }
    for link in db.execute(
        select(NetworkLink).where(NetworkLink.college_id == college_id)
    ).scalars():
        src = all_devs.get(link.source_device_id)
        dst = all_devs.get(link.target_device_id)
        if src and dst and (
            src.status == DeviceStatus.OFFLINE or dst.status == DeviceStatus.OFFLINE
        ):
            link.status = DeviceStatus.DEGRADED
        else:
            link.status = DeviceStatus.ONLINE

    db.commit()
    return build_topology_graph(db, college_id=college_id)


def build_topology_graph(db: Session, *, college_id: str) -> NetworkTopologyGraph:
    settings = get_settings()
    sites = list(
        db.execute(
            select(NetworkSite)
            .where(NetworkSite.college_id == college_id)
            .order_by(NetworkSite.code)
        )
        .scalars()
        .all()
    )
    vlans = list(
        db.execute(
            select(NetworkVlan)
            .where(NetworkVlan.college_id == college_id)
            .order_by(NetworkVlan.vlan_tag)
        )
        .scalars()
        .all()
    )
    devices = list(
        db.execute(
            select(NetworkDevice)
            .where(NetworkDevice.college_id == college_id)
            .order_by(NetworkDevice.hostname)
        )
        .scalars()
        .all()
    )
    links = list(
        db.execute(select(NetworkLink).where(NetworkLink.college_id == college_id)).scalars().all()
    )

    latencies: list[float] = []
    device_reads: list[NetworkDeviceRead] = []
    for dev in devices:
        latest_log = db.execute(
            select(NetworkHealthLog)
            .where(NetworkHealthLog.device_id == dev.id)
            .order_by(NetworkHealthLog.checked_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        lat = latest_log.latency_ms if latest_log else None
        if lat is not None:
            latencies.append(lat)
        read_obj = NetworkDeviceRead.model_validate(dev)
        read_obj.latest_latency_ms = lat
        device_reads.append(read_obj)

    online = sum(1 for d in devices if d.status == DeviceStatus.ONLINE)
    degraded = sum(1 for d in devices if d.status == DeviceStatus.DEGRADED)
    offline = sum(1 for d in devices if d.status == DeviceStatus.OFFLINE)
    unconf = sum(1 for d in devices if d.status == DeviceStatus.UNCONFIGURED)
    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else None

    return NetworkTopologyGraph(
        college_id=college_id,
        sites=[NetworkSiteRead.model_validate(s) for s in sites],
        vlans=[NetworkVlanRead.model_validate(v) for v in vlans],
        devices=device_reads,
        links=[NetworkLinkRead.model_validate(lnk) for lnk in links],
        summary=NetworkHealthSummary(
            total_devices=len(devices),
            online_count=online,
            degraded_count=degraded,
            offline_count=offline,
            unconfigured_count=unconf,
            avg_latency_ms=avg_lat,
            ai_independent=True,
            monitor_mode=settings.NETWORK_MONITOR_MODE,
        ),
    )
