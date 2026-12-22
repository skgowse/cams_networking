from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CameraManufacturer, DeviceStatus, StreamProtocol


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class NvrDvrCreate(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=120)
    manufacturer: CameraManufacturer = CameraManufacturer.SIMULATED
    channel_count: int = Field(default=16, ge=1, le=128)
    network_device_id: str | None = None
    # Sensitive connection fields encrypted server-side; never returned in Read schemas
    host: str | None = Field(default=None, max_length=120)
    port: int | None = Field(default=554, ge=1, le=65535)
    username: str | None = Field(default=None, max_length=80)
    password: str | None = Field(default=None, max_length=128)


class NvrDvrUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    status: DeviceStatus | None = None
    password: str | None = Field(default=None, max_length=128)


class NvrDvrRead(ORMBase):
    id: str
    college_id: str
    network_device_id: str | None
    code: str
    name: str
    manufacturer: CameraManufacturer
    channel_count: int
    status: DeviceStatus
    has_credentials_configured: bool = False
    created_at: datetime


class CameraCreate(BaseModel):
    department_id: str
    classroom_id: str
    nvr_dvr_id: str | None = None
    network_device_id: str | None = None
    camera_code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=120)
    manufacturer: CameraManufacturer = CameraManufacturer.SIMULATED
    protocol: StreamProtocol = StreamProtocol.SIMULATED
    supports_onvif: bool = False
    onvif_profile: str | None = Field(default=None, max_length=40)
    nvr_channel_number: int | None = Field(default=None, ge=1, le=128)
    sample_interval_sec: int = Field(default=8, ge=2, le=120)
    # Sensitive stream details encrypted server-side; NEVER exposed to frontend
    stream_host: str | None = Field(default=None, max_length=120)
    stream_port: int | None = Field(default=554, ge=1, le=65535)
    stream_path: str | None = Field(default=None, max_length=200)
    username: str | None = Field(default=None, max_length=80)
    password: str | None = Field(default=None, max_length=128)


class CameraUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    status: DeviceStatus | None = None
    sample_interval_sec: int | None = Field(default=None, ge=2, le=120)
    supports_onvif: bool | None = None
    onvif_profile: str | None = Field(default=None, max_length=40)
    password: str | None = Field(default=None, max_length=128)


class CameraRead(ORMBase):
    """Sanitized camera view: omits all stream URLs, IPs, and credentials."""

    id: str
    college_id: str
    department_id: str
    classroom_id: str
    nvr_dvr_id: str | None
    network_device_id: str | None
    camera_code: str
    name: str
    manufacturer: CameraManufacturer
    protocol: StreamProtocol
    supports_onvif: bool
    onvif_profile: str | None
    nvr_channel_number: int | None
    sample_interval_sec: int
    status: DeviceStatus
    last_connected_at: datetime | None
    has_stream_credentials: bool = False


class CameraHealthLogRead(ORMBase):
    id: str
    camera_id: str
    status: DeviceStatus
    latency_ms: int | None
    error_message: str | None
    checked_at: datetime


class CameraHealthSweepRequest(BaseModel):
    camera_id: str | None = None
    simulate_offline_codes: list[str] = Field(default_factory=list)


class ClassroomOptionRead(ORMBase):
    id: str
    department_id: str
    building: str
    floor: str
    room_number: str
    capacity: int
    is_lab: bool
