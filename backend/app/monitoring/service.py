"""Operational infrastructure and CCTV monitoring aggregation service.

Architectural Decision 3: Completely independent of `app.ai`. Continues
reporting switch, server, NVR, and camera health even when AI is disabled.
"""

from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cctv.service import run_camera_health_sweep
from app.core.config import get_settings
from app.models.cctv import Camera, NvrDvrDevice, StreamSession
from app.models.enums import DeviceStatus
from app.models.networking import NetworkDevice, NetworkHealthLog
from app.networking.service import run_network_probe_sweep
from app.schemas.monitoring import (
    CctvHealthMetrics,
    LatencyPoint,
    MonitoringAlert,
    MonitoringOverviewResponse,
    NetworkHealthMetrics,
    VendorCountPoint,
)


def build_monitoring_overview(db: Session, *, college_id: str) -> MonitoringOverviewResponse:
    settings = get_settings()

    net_devices = list(
        db.execute(select(NetworkDevice).where(NetworkDevice.college_id == college_id))
        .scalars()
        .all()
    )
    nvrs = list(
        db.execute(select(NvrDvrDevice).where(NvrDvrDevice.college_id == college_id))
        .scalars()
        .all()
    )
    cameras = list(
        db.execute(select(Camera).where(Camera.college_id == college_id)).scalars().all()
    )

    active_streams = int(
        db.execute(
            select(func.count())
            .select_from(StreamSession)
            .join(Camera, Camera.id == StreamSession.camera_id)
            .where(Camera.college_id == college_id, StreamSession.is_active.is_(True))
        ).scalar_one()
    )

    # Recent network probe latency points for Recharts line/area chart
    recent_net_logs = db.execute(
        select(NetworkHealthLog, NetworkDevice)
        .join(NetworkDevice, NetworkDevice.id == NetworkHealthLog.device_id)
        .where(NetworkDevice.college_id == college_id)
        .order_by(NetworkHealthLog.checked_at.desc())
        .limit(20)
    ).all()

    latency_series: list[LatencyPoint] = []
    lat_values: list[float] = []
    for log, dev in reversed(recent_net_logs):
        if log.latency_ms is not None:
            lat_values.append(log.latency_ms)
            latency_series.append(
                LatencyPoint(
                    label=f"{dev.hostname} ({log.checked_at.strftime('%H:%M:%S')})",
                    hostname=dev.hostname,
                    latency_ms=log.latency_ms,
                    status=log.status,
                    checked_at=log.checked_at,
                )
            )

    vendor_counts = Counter(cam.manufacturer.value for cam in cameras)
    vendor_distribution = [
        VendorCountPoint(manufacturer=k, count=v) for k, v in sorted(vendor_counts.items())
    ]

    alerts: list[MonitoringAlert] = []
    for dev in net_devices:
        if dev.status in (DeviceStatus.OFFLINE, DeviceStatus.DEGRADED):
            alerts.append(
                MonitoringAlert(
                    severity="critical" if dev.status == DeviceStatus.OFFLINE else "warning",
                    source_type="network_device",
                    code_or_host=dev.hostname,
                    status=dev.status,
                    message=(
                        f"Network device {dev.hostname} ({dev.device_type.value}) "
                        f"is {dev.status.value}"
                    ),
                )
            )
    for nvr in nvrs:
        if nvr.status in (DeviceStatus.OFFLINE, DeviceStatus.DEGRADED):
            alerts.append(
                MonitoringAlert(
                    severity="critical" if nvr.status == DeviceStatus.OFFLINE else "warning",
                    source_type="nvr_dvr",
                    code_or_host=nvr.code,
                    status=nvr.status,
                    message=f"NVR/DVR {nvr.code} ({nvr.manufacturer.value}) is {nvr.status.value}",
                )
            )
    for cam in cameras:
        if cam.status in (DeviceStatus.OFFLINE, DeviceStatus.DEGRADED, DeviceStatus.UNCONFIGURED):
            sev = "critical" if cam.status == DeviceStatus.OFFLINE else "warning"
            alerts.append(
                MonitoringAlert(
                    severity=sev,
                    source_type="camera",
                    code_or_host=cam.camera_code,
                    status=cam.status,
                    message=(
                        f"Camera {cam.camera_code} ({cam.manufacturer.value}) "
                        f"is {cam.status.value}"
                    ),
                )
            )

    return MonitoringOverviewResponse(
        college_id=college_id,
        generated_at=datetime.now(UTC),
        ai_independent=True,
        ai_subsystem_enabled=settings.AI_ENABLED,
        network=NetworkHealthMetrics(
            total_devices=len(net_devices),
            online=sum(1 for d in net_devices if d.status == DeviceStatus.ONLINE),
            degraded=sum(1 for d in net_devices if d.status == DeviceStatus.DEGRADED),
            offline=sum(1 for d in net_devices if d.status == DeviceStatus.OFFLINE),
            unconfigured=sum(1 for d in net_devices if d.status == DeviceStatus.UNCONFIGURED),
            avg_latency_ms=round(sum(lat_values) / len(lat_values), 2) if lat_values else None,
        ),
        cctv=CctvHealthMetrics(
            total_nvrs=len(nvrs),
            total_cameras=len(cameras),
            online_cameras=sum(1 for c in cameras if c.status == DeviceStatus.ONLINE),
            offline_cameras=sum(1 for c in cameras if c.status == DeviceStatus.OFFLINE),
            degraded_cameras=sum(1 for c in cameras if c.status == DeviceStatus.DEGRADED),
            unconfigured_cameras=sum(
                1 for c in cameras if c.status == DeviceStatus.UNCONFIGURED
            ),
            active_streams=active_streams,
        ),
        latency_series=latency_series,
        vendor_distribution=vendor_distribution,
        alerts=alerts,
    )


def refresh_all_infrastructure_probes(
    db: Session,
    *,
    college_id: str,
    simulate_offline_devices: list[str] | None = None,
    simulate_offline_cameras: list[str] | None = None,
) -> MonitoringOverviewResponse:
    run_network_probe_sweep(
        db,
        college_id=college_id,
        simulate_offline_hostnames=simulate_offline_devices,
    )
    run_camera_health_sweep(
        db,
        college_id=college_id,
        simulate_offline_codes=simulate_offline_cameras,
    )
    return build_monitoring_overview(db, college_id=college_id)
