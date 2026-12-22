from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cctv.adapters import (
    SimulatedCCTVAdapter,
    decrypt_device_secret_payload,
    encrypt_device_secret_payload,
)
from app.cctv.registry import VENDOR_PROFILES
from app.models.academic import Classroom, Department
from app.models.cctv import Camera, CameraHealthLog, NvrDvrDevice
from app.models.enums import DeviceStatus
from app.models.networking import NetworkDevice
from app.schemas.cctv import (
    CameraCreate,
    CameraRead,
    CameraUpdate,
    NvrDvrCreate,
    NvrDvrRead,
    NvrDvrUpdate,
)
from app.services.audit import record_audit_log


def _to_nvr_read(nvr: NvrDvrDevice) -> NvrDvrRead:
    out = NvrDvrRead.model_validate(nvr)
    out.has_credentials_configured = bool(nvr.encrypted_connection_config)
    return out


def _to_camera_read(cam: Camera) -> CameraRead:
    out = CameraRead.model_validate(cam)
    out.has_stream_credentials = bool(cam.encrypted_stream_config)
    return out


def create_nvr_dvr(
    db: Session, *, college_id: str, payload: NvrDvrCreate, actor_user_id: str
) -> NvrDvrRead:
    if payload.network_device_id:
        nd = db.get(NetworkDevice, payload.network_device_id)
        if nd is None or nd.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Linked network device does not belong to this college",
            )

    encrypted = encrypt_device_secret_payload(
        {
            "host": payload.host,
            "port": payload.port,
            "username": payload.username,
            "password": payload.password,
        }
    )

    nvr = NvrDvrDevice(
        college_id=college_id,
        network_device_id=payload.network_device_id,
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        manufacturer=payload.manufacturer,
        channel_count=payload.channel_count,
        encrypted_connection_config=encrypted or None,
        status=DeviceStatus.ONLINE if encrypted else DeviceStatus.UNCONFIGURED,
    )
    db.add(nvr)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="NVR/DVR code already exists in this college",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="cctv.nvr.created",
        resource_type="nvr_dvr",
        resource_id=nvr.id,
        after_state={"code": nvr.code, "manufacturer": nvr.manufacturer.value},
    )
    db.commit()
    db.refresh(nvr)
    return _to_nvr_read(nvr)


def update_nvr_dvr(
    db: Session, *, nvr: NvrDvrDevice, payload: NvrDvrUpdate, actor_user_id: str
) -> NvrDvrRead:
    if payload.name is not None:
        nvr.name = payload.name.strip()
    if payload.status is not None:
        nvr.status = payload.status
    if payload.password:
        current = decrypt_device_secret_payload(nvr.encrypted_connection_config)
        current["password"] = payload.password
        nvr.encrypted_connection_config = encrypt_device_secret_payload(current)

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=nvr.college_id,
        action="cctv.nvr.updated",
        resource_type="nvr_dvr",
        resource_id=nvr.id,
        after_state={"status": nvr.status.value},
    )
    db.commit()
    db.refresh(nvr)
    return _to_nvr_read(nvr)


def create_camera(
    db: Session, *, college_id: str, payload: CameraCreate, actor_user_id: str
) -> CameraRead:
    dept = db.get(Department, payload.department_id)
    if dept is None or dept.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Department does not belong to this college",
        )
    room = db.get(Classroom, payload.classroom_id)
    if room is None or room.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Classroom does not belong to this college",
        )

    if payload.nvr_dvr_id:
        nvr = db.get(NvrDvrDevice, payload.nvr_dvr_id)
        if nvr is None or nvr.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="NVR/DVR does not belong to this college",
            )
        if payload.nvr_channel_number is not None:
            if payload.nvr_channel_number > nvr.channel_count:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Channel {payload.nvr_channel_number} exceeds NVR capacity "
                        f"({nvr.channel_count})"
                    ),
                )
            occupied = db.execute(
                select(Camera).where(
                    Camera.nvr_dvr_id == nvr.id,
                    Camera.nvr_channel_number == payload.nvr_channel_number,
                )
            ).scalar_one_or_none()
            if occupied is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"NVR channel {payload.nvr_channel_number} is already assigned",
                )

    if payload.network_device_id:
        nd = db.get(NetworkDevice, payload.network_device_id)
        if nd is None or nd.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Network device does not belong to this college",
            )

    vendor_profile = VENDOR_PROFILES[payload.manufacturer]
    channel = payload.nvr_channel_number or 1
    resolved_path = payload.stream_path or vendor_profile.rtsp_path_template.format(channel=channel)

    encrypted = encrypt_device_secret_payload(
        {
            "stream_host": payload.stream_host,
            "stream_port": payload.stream_port,
            "stream_path": resolved_path,
            "username": payload.username,
            "password": payload.password,
        }
    )

    cam = Camera(
        college_id=college_id,
        department_id=payload.department_id,
        classroom_id=payload.classroom_id,
        nvr_dvr_id=payload.nvr_dvr_id,
        network_device_id=payload.network_device_id,
        camera_code=payload.camera_code.strip().upper(),
        name=payload.name.strip(),
        manufacturer=payload.manufacturer,
        protocol=payload.protocol,
        supports_onvif=payload.supports_onvif,
        onvif_profile=payload.onvif_profile,
        nvr_channel_number=payload.nvr_channel_number,
        encrypted_stream_config=encrypted or None,
        sample_interval_sec=payload.sample_interval_sec,
        status=DeviceStatus.UNCONFIGURED if not encrypted else DeviceStatus.ONLINE,
    )
    db.add(cam)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Camera code already exists in this college",
        ) from exc

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="cctv.camera.created",
        resource_type="camera",
        resource_id=cam.id,
        after_state={
            "camera_code": cam.camera_code,
            "manufacturer": cam.manufacturer.value,
            "classroom_id": cam.classroom_id,
        },
    )
    db.commit()
    db.refresh(cam)
    return _to_camera_read(cam)


def update_camera(
    db: Session, *, camera: Camera, payload: CameraUpdate, actor_user_id: str
) -> CameraRead:
    if payload.name is not None:
        camera.name = payload.name.strip()
    if payload.status is not None:
        camera.status = payload.status
    if payload.sample_interval_sec is not None:
        camera.sample_interval_sec = payload.sample_interval_sec
    if payload.supports_onvif is not None:
        camera.supports_onvif = payload.supports_onvif
    if payload.onvif_profile is not None:
        camera.onvif_profile = payload.onvif_profile
    if payload.password:
        current = decrypt_device_secret_payload(camera.encrypted_stream_config)
        current["password"] = payload.password
        camera.encrypted_stream_config = encrypt_device_secret_payload(current)

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=camera.college_id,
        action="cctv.camera.updated",
        resource_type="camera",
        resource_id=camera.id,
        after_state={"status": camera.status.value},
    )
    db.commit()
    db.refresh(camera)
    return _to_camera_read(camera)


def run_camera_health_sweep(
    db: Session,
    *,
    college_id: str,
    camera_id: str | None = None,
    simulate_offline_codes: list[str] | None = None,
) -> list[CameraRead]:
    offline_codes = {c.strip().upper() for c in (simulate_offline_codes or [])}
    stmt = select(Camera).where(Camera.college_id == college_id)
    if camera_id:
        stmt = stmt.where(Camera.id == camera_id)
    cameras = list(db.execute(stmt.order_by(Camera.camera_code)).scalars().all())
    if camera_id and not cameras:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    adapter = SimulatedCCTVAdapter()
    for cam in cameras:
        decrypted = decrypt_device_secret_payload(cam.encrypted_stream_config)
        res = adapter.check_health(
            camera_code=cam.camera_code,
            manufacturer=cam.manufacturer,
            decrypted_config=decrypted,
            force_offline=(cam.camera_code.upper() in offline_codes),
        )
        cam.status = res.status
        if res.status == DeviceStatus.ONLINE:
            cam.last_connected_at = res.checked_at
        db.add(
            CameraHealthLog(
                camera_id=cam.id,
                status=res.status,
                latency_ms=res.latency_ms,
                error_message=None if res.status == DeviceStatus.ONLINE else res.message,
                checked_at=res.checked_at,
            )
        )

    db.commit()
    return [_to_camera_read(c) for c in cameras]


def resolve_camera_stream_config_internal(db: Session, *, camera_id: str) -> dict:
    """Internal backend-only resolver for Streaming & AI services. Never expose via REST."""
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise ValueError("Camera not found")
    cfg = decrypt_device_secret_payload(cam.encrypted_stream_config)
    return {
        "camera_id": cam.id,
        "camera_code": cam.camera_code,
        "manufacturer": cam.manufacturer.value,
        "protocol": cam.protocol.value,
        **cfg,
    }
