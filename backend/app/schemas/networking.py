from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DeviceStatus, NetworkDeviceType


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class NetworkSiteCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=150)
    building: str | None = Field(default=None, max_length=100)


class NetworkSiteRead(ORMBase):
    id: str
    college_id: str
    code: str
    name: str
    building: str | None


class NetworkVlanCreate(BaseModel):
    site_id: str | None = None
    vlan_tag: int = Field(ge=1, le=4094)
    name: str = Field(min_length=2, max_length=100)
    subnet_cidr: str = Field(min_length=7, max_length=40)
    purpose: str = Field(default="cctv", max_length=60)


class NetworkVlanRead(ORMBase):
    id: str
    college_id: str
    site_id: str | None
    vlan_tag: int
    name: str
    subnet_cidr: str
    purpose: str


class NetworkDeviceCreate(BaseModel):
    site_id: str | None = None
    vlan_id: str | None = None
    hostname: str = Field(min_length=2, max_length=120)
    device_type: NetworkDeviceType
    vendor: str | None = Field(default=None, max_length=80)
    management_ip: str | None = Field(default=None, max_length=64)
    status: DeviceStatus = DeviceStatus.UNCONFIGURED


class NetworkDeviceUpdate(BaseModel):
    site_id: str | None = None
    vlan_id: str | None = None
    vendor: str | None = Field(default=None, max_length=80)
    management_ip: str | None = Field(default=None, max_length=64)
    status: DeviceStatus | None = None


class NetworkDeviceRead(ORMBase):
    id: str
    college_id: str
    site_id: str | None
    vlan_id: str | None
    hostname: str
    device_type: NetworkDeviceType
    vendor: str | None
    management_ip: str | None
    status: DeviceStatus
    last_seen_at: datetime | None
    latest_latency_ms: float | None = None


class NetworkLinkCreate(BaseModel):
    source_device_id: str
    target_device_id: str
    source_port: str | None = Field(default=None, max_length=50)
    target_port: str | None = Field(default=None, max_length=50)
    bandwidth_mbps: int = Field(default=1000, ge=10, le=100000)


class NetworkLinkRead(ORMBase):
    id: str
    college_id: str
    source_device_id: str
    target_device_id: str
    source_port: str | None
    target_port: str | None
    bandwidth_mbps: int
    status: DeviceStatus


class NetworkHealthLogRead(ORMBase):
    id: str
    device_id: str
    status: DeviceStatus
    latency_ms: float | None
    packet_loss_pct: float | None
    detail: str | None
    checked_at: datetime


class NetworkProbeRequest(BaseModel):
    device_id: str | None = None
    simulate_offline_hostnames: list[str] = Field(default_factory=list)


class NetworkHealthSummary(BaseModel):
    total_devices: int
    online_count: int
    degraded_count: int
    offline_count: int
    unconfigured_count: int
    avg_latency_ms: float | None
    ai_independent: bool = True
    monitor_mode: str


class NetworkTopologyGraph(BaseModel):
    college_id: str
    sites: list[NetworkSiteRead]
    vlans: list[NetworkVlanRead]
    devices: list[NetworkDeviceRead]
    links: list[NetworkLinkRead]
    summary: NetworkHealthSummary
