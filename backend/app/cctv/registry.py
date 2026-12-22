from dataclasses import dataclass

from app.models.enums import CameraManufacturer


@dataclass(frozen=True)
class VendorProfile:
    manufacturer: CameraManufacturer
    display_name: str
    default_rtsp_port: int
    supports_onvif_profiles: tuple[str, ...]
    rtsp_path_template: str
    notes: str


VENDOR_PROFILES: dict[CameraManufacturer, VendorProfile] = {
    CameraManufacturer.HIKVISION: VendorProfile(
        manufacturer=CameraManufacturer.HIKVISION,
        display_name="Hikvision (IP / NVR)",
        default_rtsp_port=554,
        supports_onvif_profiles=("Profile S", "Profile T"),
        rtsp_path_template="/Streaming/Channels/{channel}02",
        notes=(
            "Prefer sub-stream (02) for multi-camera classroom inference; ISAPI/ONVIF configurable."
        ),
    ),
    CameraManufacturer.DAHUA: VendorProfile(
        manufacturer=CameraManufacturer.DAHUA,
        display_name="Dahua (IP / XVR / NVR)",
        default_rtsp_port=554,
        supports_onvif_profiles=("Profile S",),
        rtsp_path_template="/cam/realmonitor?channel={channel}&subtype=1",
        notes="ONVIF support varies by firmware; subtype=1 selects secondary stream.",
    ),
    CameraManufacturer.UNIVIEW: VendorProfile(
        manufacturer=CameraManufacturer.UNIVIEW,
        display_name="Uniview (UNV)",
        default_rtsp_port=554,
        supports_onvif_profiles=("Profile S",),
        rtsp_path_template="/unicast/c{channel}/s1/live",
        notes="ONVIF Profile S compatible; configurable stream path.",
    ),
    CameraManufacturer.GENERIC_ONVIF: VendorProfile(
        manufacturer=CameraManufacturer.GENERIC_ONVIF,
        display_name="Generic ONVIF Device",
        default_rtsp_port=554,
        supports_onvif_profiles=("Profile S",),
        rtsp_path_template="/stream1",
        notes="Resolves RTSP URI dynamically via ONVIF GetStreamUri where supported.",
    ),
    CameraManufacturer.ANALOG_DVR: VendorProfile(
        manufacturer=CameraManufacturer.ANALOG_DVR,
        display_name="Analog DVR/NVR Channel",
        default_rtsp_port=554,
        supports_onvif_profiles=(),
        rtsp_path_template="/ch{channel}/sub",
        notes="Analog cameras connected via coaxial/BNC into DVR/NVR channel multiplexer.",
    ),
    CameraManufacturer.SIMULATED: VendorProfile(
        manufacturer=CameraManufacturer.SIMULATED,
        display_name="Simulated Classroom Camera",
        default_rtsp_port=0,
        supports_onvif_profiles=("Simulated",),
        rtsp_path_template="/simulated/{channel}",
        notes="Development/testing adapter requiring no physical hardware.",
    ),
}


def list_supported_vendors() -> list[dict]:
    return [
        {
            "manufacturer": p.manufacturer.value,
            "display_name": p.display_name,
            "default_rtsp_port": p.default_rtsp_port,
            "supports_onvif_profiles": list(p.supports_onvif_profiles),
            "notes": p.notes,
        }
        for p in VENDOR_PROFILES.values()
    ]
