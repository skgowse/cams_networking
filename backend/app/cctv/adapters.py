import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.core.security import SecretBox
from app.models.enums import CameraManufacturer, DeviceStatus


@dataclass(frozen=True)
class CameraHealthCheckResult:
    camera_code: str
    status: DeviceStatus
    latency_ms: int | None
    checked_at: datetime
    message: str


class CCTVDeviceAdapter(Protocol):
    def check_health(
        self,
        *,
        camera_code: str,
        manufacturer: CameraManufacturer,
        decrypted_config: dict | None,
    ) -> CameraHealthCheckResult:
        ...


class SimulatedCCTVAdapter(CCTVDeviceAdapter):
    """Simulated multi-vendor adapter used until college IT authorises live RTSP/NVR access."""

    def check_health(
        self,
        *,
        camera_code: str,
        manufacturer: CameraManufacturer,
        decrypted_config: dict | None,
        force_offline: bool = False,
    ) -> CameraHealthCheckResult:
        if force_offline:
            return CameraHealthCheckResult(
                camera_code=camera_code,
                status=DeviceStatus.OFFLINE,
                latency_ms=None,
                checked_at=datetime.now(UTC),
                message=f"Simulated stream interruption ({manufacturer.value})",
            )
        latency = 10 + (sum(ord(c) for c in camera_code) % 25)
        return CameraHealthCheckResult(
            camera_code=camera_code,
            status=DeviceStatus.ONLINE,
            latency_ms=latency,
            checked_at=datetime.now(UTC),
            message=f"Simulated {manufacturer.value} stream healthy",
        )


def encrypt_device_secret_payload(payload: dict) -> str:
    """Encrypts device credentials/stream parameters with application SecretBox."""
    clean = {k: v for k, v in payload.items() if v is not None and v != ""}
    if not clean:
        return ""
    box = SecretBox()
    return box.encrypt(json.dumps(clean))


def decrypt_device_secret_payload(ciphertext: str | None) -> dict:
    """Backend-only decryption helper for streaming and AI services (never exposed to frontend)."""
    if not ciphertext:
        return {}
    box = SecretBox()
    return json.loads(box.decrypt(ciphertext))
