from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CameraManufacturer, DeviceStatus, StreamProtocol


class NvrDvrDevice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "nvr_dvrs"
    __table_args__ = (UniqueConstraint("college_id", "code", name="uq_nvr_college_code"),)

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    network_device_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_devices.id", ondelete="SET NULL")
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacturer: Mapped[CameraManufacturer] = mapped_column(
        Enum(CameraManufacturer, native_enum=False, length=30),
        default=CameraManufacturer.SIMULATED,
        nullable=False,
    )
    channel_count: Mapped[int] = mapped_column(Integer, default=16, nullable=False)
    encrypted_connection_config: Mapped[str | None] = mapped_column(Text)
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, native_enum=False, length=30),
        default=DeviceStatus.UNCONFIGURED,
        nullable=False,
    )


class Camera(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cameras"
    __table_args__ = (UniqueConstraint("college_id", "camera_code", name="uq_cam_college_code"),)

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    classroom_id: Mapped[str] = mapped_column(
        ForeignKey("classrooms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    nvr_dvr_id: Mapped[str | None] = mapped_column(
        ForeignKey("nvr_dvrs.id", ondelete="SET NULL"), index=True
    )
    network_device_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_devices.id", ondelete="SET NULL")
    )
    camera_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacturer: Mapped[CameraManufacturer] = mapped_column(
        Enum(CameraManufacturer, native_enum=False, length=30),
        default=CameraManufacturer.SIMULATED,
        nullable=False,
    )
    protocol: Mapped[StreamProtocol] = mapped_column(
        Enum(StreamProtocol, native_enum=False, length=30),
        default=StreamProtocol.SIMULATED,
        nullable=False,
    )
    onvif_profile: Mapped[str | None] = mapped_column(String(40))
    nvr_channel_number: Mapped[int | None] = mapped_column(Integer)
    supports_onvif: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Encrypted stream URL & credentials; NEVER returned to frontend clients
    encrypted_stream_config: Mapped[str | None] = mapped_column(Text)
    sample_interval_sec: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, native_enum=False, length=30),
        default=DeviceStatus.UNCONFIGURED,
        nullable=False,
        index=True,
    )
    last_connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CameraHealthLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "camera_health_logs"

    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, native_enum=False, length=30), nullable=False
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(String(500))
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class StreamSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stream_sessions"

    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # ai_engine | admin_proxy
    consumer_type: Mapped[str] = mapped_column(String(40), nullable=False)
    requested_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
