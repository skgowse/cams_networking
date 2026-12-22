from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CameraManufacturer, StreamProtocol


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OnvifCapabilityResponse(BaseModel):
    camera_id: str
    camera_code: str
    manufacturer: CameraManufacturer
    protocol: StreamProtocol
    onvif_supported: bool
    detected_profiles: list[str]
    resolved_transport: str
    fallback_used: bool
    notes: str
    # Never include raw RTSP URL or credentials


class StreamSessionStartRequest(BaseModel):
    camera_id: str
    consumer_type: str = Field(default="admin_proxy", pattern="^(admin_proxy|ai_engine)$")


class StreamSessionRead(ORMBase):
    id: str
    camera_id: str
    camera_code: str = ""
    camera_name: str = ""
    manufacturer: CameraManufacturer = CameraManufacturer.SIMULATED
    consumer_type: str
    is_active: bool
    started_at: datetime
    ended_at: datetime | None
    proxy_preview_path: str | None = None
    direct_camera_access_blocked: bool = True


class PreviewFrameResponse(BaseModel):
    session_id: str
    camera_id: str
    camera_code: str
    captured_at: datetime
    encoding: str
    width: int
    height: int
    frame_data_uri: str
    proxied_by_backend: bool = True
