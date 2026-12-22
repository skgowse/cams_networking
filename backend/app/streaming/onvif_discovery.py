from dataclasses import dataclass

from app.cctv.registry import VENDOR_PROFILES
from app.models.cctv import Camera
from app.models.enums import CameraManufacturer, StreamProtocol


@dataclass(frozen=True)
class CapabilityDiscoveryResult:
    onvif_supported: bool
    detected_profiles: list[str]
    resolved_transport: str
    fallback_used: bool
    notes: str


def discover_camera_capabilities(
    camera: Camera, has_credentials: bool
) -> CapabilityDiscoveryResult:
    """Discovers ONVIF/RTSP capabilities with graceful vendor fallback.

    ONVIF support varies across Hikvision, Dahua, Uniview, and Analog DVRs.
    """
    profile = VENDOR_PROFILES[camera.manufacturer]

    if camera.manufacturer == CameraManufacturer.SIMULATED:
        return CapabilityDiscoveryResult(
            onvif_supported=False,
            detected_profiles=["Simulated"],
            resolved_transport="simulated_frame_generator",
            fallback_used=False,
            notes="Simulated stream source active; no live RTSP/ONVIF device queried.",
        )

    if camera.manufacturer == CameraManufacturer.ANALOG_DVR:
        return CapabilityDiscoveryResult(
            onvif_supported=False,
            detected_profiles=[],
            resolved_transport=f"dvr_rtsp_channel_{camera.nvr_channel_number or 1}",
            fallback_used=True,
            notes=(
                "Analog DVR channel does not expose native ONVIF; "
                "using vendor RTSP channel template."
            ),
        )

    if camera.supports_onvif and profile.supports_onvif_profiles:
        selected = (
            [camera.onvif_profile]
            if camera.onvif_profile and camera.onvif_profile in profile.supports_onvif_profiles
            else list(profile.supports_onvif_profiles)
        )
        suffix = " (credentials configured)" if has_credentials else " (awaiting live credentials)"
        return CapabilityDiscoveryResult(
            onvif_supported=True,
            detected_profiles=selected,
            resolved_transport="onvif_rtsp_substream",
            fallback_used=False,
            notes=f"{profile.display_name} ONVIF ready{suffix}.",
        )

    # Device does not support ONVIF -> fall back cleanly to configured RTSP / HTTP snapshot
    transport = (
        "http_snapshot"
        if camera.protocol == StreamProtocol.HTTP_SNAPSHOT
        else "vendor_rtsp_template"
    )
    return CapabilityDiscoveryResult(
        onvif_supported=False,
        detected_profiles=[],
        resolved_transport=transport,
        fallback_used=True,
        notes=(
            f"ONVIF disabled or unsupported on {camera.camera_code}; "
            f"fell back to {transport}."
        ),
    )
