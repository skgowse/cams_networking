from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DeviceStatus, NetworkDeviceType


class NetworkSite(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "network_sites"
    __table_args__ = (UniqueConstraint("college_id", "code", name="uq_net_site_college_code"),)

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    building: Mapped[str | None] = mapped_column(String(100))


class NetworkVlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "network_vlans"
    __table_args__ = (UniqueConstraint("college_id", "vlan_tag", name="uq_net_vlan_college_tag"),)

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    site_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_sites.id", ondelete="SET NULL"), index=True
    )
    vlan_tag: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    subnet_cidr: Mapped[str] = mapped_column(String(40), nullable=False)
    purpose: Mapped[str] = mapped_column(String(60), default="cctv", nullable=False)


class NetworkDevice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "network_devices"
    __table_args__ = (UniqueConstraint("college_id", "hostname", name="uq_net_dev_college_host"),)

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    site_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_sites.id", ondelete="SET NULL"), index=True
    )
    vlan_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_vlans.id", ondelete="SET NULL"), index=True
    )
    hostname: Mapped[str] = mapped_column(String(120), nullable=False)
    device_type: Mapped[NetworkDeviceType] = mapped_column(
        Enum(NetworkDeviceType, native_enum=False, length=30), nullable=False
    )
    vendor: Mapped[str | None] = mapped_column(String(80))
    management_ip: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, native_enum=False, length=30),
        default=DeviceStatus.UNCONFIGURED,
        nullable=False,
        index=True,
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NetworkLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "network_links"

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_device_id: Mapped[str] = mapped_column(
        ForeignKey("network_devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_device_id: Mapped[str] = mapped_column(
        ForeignKey("network_devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_port: Mapped[str | None] = mapped_column(String(50))
    target_port: Mapped[str | None] = mapped_column(String(50))
    bandwidth_mbps: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, native_enum=False, length=30),
        default=DeviceStatus.ONLINE,
        nullable=False,
    )


class NetworkHealthLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "network_health_logs"

    device_id: Mapped[str] = mapped_column(
        ForeignKey("network_devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, native_enum=False, length=30), nullable=False
    )
    latency_ms: Mapped[float | None] = mapped_column(Float)
    packet_loss_pct: Mapped[float | None] = mapped_column(Float)
    detail: Mapped[str | None] = mapped_column(String(300))
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
