"""Backend-controlled stream proxy & frame sampler.

Architectural Decision 2: Frontend NEVER connects directly to CCTV cameras.
All preview frames and AI-consumed frames pass through this server-side layer.
"""

import base64
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cctv.service import resolve_camera_stream_config_internal
from app.core.config import get_settings
from app.models.cctv import Camera, StreamSession
from app.models.enums import DeviceStatus
from app.schemas.streaming import (
    OnvifCapabilityResponse,
    PreviewFrameResponse,
    StreamSessionRead,
)
from app.services.audit import record_audit_log
from app.streaming.onvif_discovery import discover_camera_capabilities


@dataclass(frozen=True)
class InternalSampledFrame:
    camera_id: str
    camera_code: str
    frame_index: int
    captured_at: datetime
    width: int
    height: int
    source_mode: str


def _to_session_read(
    sess: StreamSession, camera: Camera, college_id: str
) -> StreamSessionRead:
    return StreamSessionRead(
        id=sess.id,
        camera_id=camera.id,
        camera_code=camera.camera_code,
        camera_name=camera.name,
        manufacturer=camera.manufacturer,
        consumer_type=sess.consumer_type,
        is_active=sess.is_active,
        started_at=sess.started_at,
        ended_at=sess.ended_at,
        proxy_preview_path=(
            f"/api/v1/streams/colleges/{college_id}/sessions/{sess.id}/preview-frame"
            if sess.is_active
            else None
        ),
        direct_camera_access_blocked=True,
    )


def probe_camera_capabilities(db: Session, *, camera: Camera) -> OnvifCapabilityResponse:
    res = discover_camera_capabilities(camera, has_credentials=bool(camera.encrypted_stream_config))
    return OnvifCapabilityResponse(
        camera_id=camera.id,
        camera_code=camera.camera_code,
        manufacturer=camera.manufacturer,
        protocol=camera.protocol,
        onvif_supported=res.onvif_supported,
        detected_profiles=res.detected_profiles,
        resolved_transport=res.resolved_transport,
        fallback_used=res.fallback_used,
        notes=res.notes,
    )


def start_stream_session(
    db: Session,
    *,
    college_id: str,
    camera: Camera,
    consumer_type: str,
    actor_user_id: str,
) -> StreamSessionRead:
    if camera.status == DeviceStatus.MAINTENANCE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Camera is currently in maintenance mode",
        )

    sess = StreamSession(
        camera_id=camera.id,
        consumer_type=consumer_type,
        requested_by_user_id=actor_user_id,
        is_active=True,
        started_at=datetime.now(UTC),
    )
    db.add(sess)
    db.flush()

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="stream.session.started",
        resource_type="stream_session",
        resource_id=sess.id,
        after_state={"camera_code": camera.camera_code, "consumer_type": consumer_type},
    )
    db.commit()
    db.refresh(sess)
    return _to_session_read(sess, camera, college_id)


def stop_stream_session(
    db: Session,
    *,
    college_id: str,
    session_obj: StreamSession,
    camera: Camera,
    actor_user_id: str,
) -> StreamSessionRead:
    session_obj.is_active = False
    session_obj.ended_at = datetime.now(UTC)
    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="stream.session.stopped",
        resource_type="stream_session",
        resource_id=session_obj.id,
        after_state={"camera_code": camera.camera_code},
    )
    db.commit()
    db.refresh(session_obj)
    return _to_session_read(session_obj, camera, college_id)


def list_college_stream_sessions(db: Session, *, college_id: str) -> list[StreamSessionRead]:
    rows = db.execute(
        select(StreamSession, Camera)
        .join(Camera, Camera.id == StreamSession.camera_id)
        .where(Camera.college_id == college_id)
        .order_by(StreamSession.started_at.desc())
        .limit(50)
    ).all()
    return [_to_session_read(sess, cam, college_id) for sess, cam in rows]


def capture_proxied_preview_frame(
    db: Session,
    *,
    session_obj: StreamSession,
    camera: Camera,
) -> PreviewFrameResponse:
    if not session_obj.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Stream session is no longer active",
        )
    settings = get_settings()
    now = datetime.now(UTC)
    # Resolve internal config only on server side; never emit host/credentials into SVG/response
    _ = resolve_camera_stream_config_internal(db, camera_id=camera.id)

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360">'
        f'<rect width="100%" height="100%" fill="#0f172a"/>'
        f'<rect x="16" y="16" width="608" height="328" rx="8" fill="#1e293b" stroke="#38bdf8"/>'
        f'<text x="32" y="56" fill="#38bdf8" font-family="monospace" font-size="16">'
        f'SMARTATTEND BACKEND STREAM PROXY ({settings.CCTV_ADAPTER_MODE.upper()})</text>'
        f'<text x="32" y="96" fill="#f8fafc" font-family="sans-serif" font-size="18">'
        f'{camera.camera_code} — {camera.name}</text>'
        f'<text x="32" y="132" fill="#94a3b8" font-family="monospace" font-size="13">'
        f'Vendor: {camera.manufacturer.value} | Protocol: {camera.protocol.value}</text>'
        f'<text x="32" y="162" fill="#94a3b8" font-family="monospace" font-size="13">'
        f'Session: {session_obj.id[:8]} | Timestamp: {now.isoformat()}</text>'
        f'<text x="32" y="312" fill="#10b981" font-family="monospace" font-size="12">'
        f'DIRECT CAMERA ACCESS BLOCKED — PROXIED VIA BACKEND</text>'
        f"</svg>"
    )
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return PreviewFrameResponse(
        session_id=session_obj.id,
        camera_id=camera.id,
        camera_code=camera.camera_code,
        captured_at=now,
        encoding="image/svg+xml",
        width=640,
        height=360,
        frame_data_uri=f"data:image/svg+xml;base64,{encoded}",
        proxied_by_backend=True,
    )


def sample_frames_for_ai(
    db: Session,
    *,
    camera_id: str,
    count: int = 3,
) -> list[InternalSampledFrame]:
    """Internal controlled frame feeder for Phase 7 AI Attendance Engine."""
    cfg = resolve_camera_stream_config_internal(db, camera_id=camera_id)
    settings = get_settings()
    now = datetime.now(UTC)
    return [
        InternalSampledFrame(
            camera_id=camera_id,
            camera_code=cfg["camera_code"],
            frame_index=idx,
            captured_at=now,
            width=1280,
            height=720,
            source_mode=settings.CCTV_ADAPTER_MODE,
        )
        for idx in range(count)
    ]
