from datetime import datetime

from pydantic import BaseModel

from app.models.enums import DeviceStatus


class NetworkHealthMetrics(BaseModel):
    total_devices: int
    online: int
    degraded: int
    offline: int
    unconfigured: int
    avg_latency_ms: float | None


class CctvHealthMetrics(BaseModel):
    total_nvrs: int
    total_cameras: int
    online_cameras: int
    offline_cameras: int
    degraded_cameras: int
    unconfigured_cameras: int
    active_streams: int


class LatencyPoint(BaseModel):
    label: str
    hostname: str
    latency_ms: float
    status: DeviceStatus
    checked_at: datetime


class VendorCountPoint(BaseModel):
    manufacturer: str
    count: int


class MonitoringAlert(BaseModel):
    severity: str  # critical | warning | info
    source_type: str  # network_device | nvr_dvr | camera
    code_or_host: str
    status: DeviceStatus
    message: str


class MonitoringOverviewResponse(BaseModel):
    college_id: str
    generated_at: datetime
    ai_independent: bool = True
    ai_subsystem_enabled: bool
    network: NetworkHealthMetrics
    cctv: CctvHealthMetrics
    latency_series: list[LatencyPoint]
    vendor_distribution: list[VendorCountPoint]
    alerts: list[MonitoringAlert]
