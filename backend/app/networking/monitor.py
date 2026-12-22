"""Independent network monitoring interface.

Architectural Decision 3: This module MUST remain completely decoupled from
`app.ai`. Network reachability, latency, topology, and device uptime continue
operating even if AI models or inference workers are unavailable.
"""

import socket
import time
from dataclasses import dataclass
from datetime import UTC, datetime

from app.models.enums import DeviceStatus


@dataclass(frozen=True)
class DeviceProbeResult:
    hostname: str
    status: DeviceStatus
    latency_ms: float | None
    packet_loss_pct: float
    checked_at: datetime
    mode: str
    detail: str


def probe_device_simulated(
    hostname: str,
    *,
    force_offline: bool = False,
) -> DeviceProbeResult:
    if force_offline:
        return DeviceProbeResult(
            hostname=hostname,
            status=DeviceStatus.OFFLINE,
            latency_ms=None,
            packet_loss_pct=100.0,
            checked_at=datetime.now(UTC),
            mode="simulated",
            detail="Simulated packet timeout (independent of AI subsystem)",
        )
    # Deterministic low latency derived from hostname hash for realistic dev telemetry
    jitter = round(2.0 + (sum(ord(ch) for ch in hostname) % 18) * 0.35, 2)
    return DeviceProbeResult(
        hostname=hostname,
        status=DeviceStatus.ONLINE,
        latency_ms=jitter,
        packet_loss_pct=0.0,
        checked_at=datetime.now(UTC),
        mode="simulated",
        detail="Simulated network probe healthy (independent of AI subsystem)",
    )


def probe_device_tcp(
    hostname: str,
    ip_address: str | None,
    port: int = 80,
    timeout_sec: float = 1.5,
) -> DeviceProbeResult:
    """Non-intrusive TCP connect probe for authorised campus networks."""
    if not ip_address:
        return DeviceProbeResult(
            hostname=hostname,
            status=DeviceStatus.UNCONFIGURED,
            latency_ms=None,
            packet_loss_pct=0.0,
            checked_at=datetime.now(UTC),
            mode="icmp_tcp",
            detail="No management IP configured",
        )
    start = time.perf_counter()
    try:
        with socket.create_connection((ip_address, port), timeout=timeout_sec):
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return DeviceProbeResult(
            hostname=hostname,
            status=DeviceStatus.ONLINE,
            latency_ms=elapsed_ms,
            packet_loss_pct=0.0,
            checked_at=datetime.now(UTC),
            mode="icmp_tcp",
            detail=f"TCP port {port} reachable",
        )
    except OSError as exc:
        return DeviceProbeResult(
            hostname=hostname,
            status=DeviceStatus.OFFLINE,
            latency_ms=None,
            packet_loss_pct=100.0,
            checked_at=datetime.now(UTC),
            mode="icmp_tcp",
            detail=f"TCP probe failed: {exc}",
        )
