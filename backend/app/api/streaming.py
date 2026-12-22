from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    require_roles,
)
from app.db.session import get_db
from app.models.cctv import Camera, StreamSession
from app.models.college import College
from app.schemas.streaming import (
    OnvifCapabilityResponse,
    PreviewFrameResponse,
    StreamSessionRead,
    StreamSessionStartRequest,
)
from app.streaming.proxy import (
    capture_proxied_preview_frame,
    list_college_stream_sessions,
    probe_camera_capabilities,
    start_stream_session,
    stop_stream_session,
)

router = APIRouter(prefix="/streams/colleges/{college_id}", tags=["Streaming & ONVIF"])

STREAM_ROLES = (
    RoleName.SUPER_ADMIN,
    RoleName.COLLEGE_ADMIN,
    RoleName.NETWORK_ENGINEER,
)


def _require_college_camera(db: Session, college_id: str, camera_id: str) -> Camera:
    cam = db.get(Camera, camera_id)
    if cam is None or cam.college_id != college_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    return cam


@router.post("/cameras/{camera_id}/discover", response_model=OnvifCapabilityResponse)
def discover_capabilities(
    college_id: str,
    camera_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*STREAM_ROLES))],
    db: Session = Depends(get_db),
) -> OnvifCapabilityResponse:
    enforce_college_scope(principal, college_id)
    cam = _require_college_camera(db, college_id, camera_id)
    return probe_camera_capabilities(db, camera=cam)


@router.get("/sessions", response_model=list[StreamSessionRead])
def list_sessions(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*STREAM_ROLES))],
    db: Session = Depends(get_db),
) -> list[StreamSessionRead]:
    enforce_college_scope(principal, college_id)
    if db.get(College, college_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")
    return list_college_stream_sessions(db, college_id=college_id)


@router.post("/sessions", response_model=StreamSessionRead, status_code=status.HTTP_201_CREATED)
def open_stream_session(
    college_id: str,
    payload: StreamSessionStartRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*STREAM_ROLES))],
    db: Session = Depends(get_db),
) -> StreamSessionRead:
    enforce_college_scope(principal, college_id)
    cam = _require_college_camera(db, college_id, payload.camera_id)
    return start_stream_session(
        db,
        college_id=college_id,
        camera=cam,
        consumer_type=payload.consumer_type,
        actor_user_id=principal.user_id,
    )


@router.post("/sessions/{session_id}/stop", response_model=StreamSessionRead)
def close_stream_session(
    college_id: str,
    session_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*STREAM_ROLES))],
    db: Session = Depends(get_db),
) -> StreamSessionRead:
    enforce_college_scope(principal, college_id)
    sess = db.get(StreamSession, session_id)
    if sess is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stream session not found"
        )
    cam = _require_college_camera(db, college_id, sess.camera_id)
    return stop_stream_session(
        db,
        college_id=college_id,
        session_obj=sess,
        camera=cam,
        actor_user_id=principal.user_id,
    )


@router.get("/sessions/{session_id}/preview-frame", response_model=PreviewFrameResponse)
def get_proxied_preview_frame(
    college_id: str,
    session_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*STREAM_ROLES))],
    db: Session = Depends(get_db),
) -> PreviewFrameResponse:
    enforce_college_scope(principal, college_id)
    sess = db.get(StreamSession, session_id)
    if sess is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stream session not found"
        )
    cam = _require_college_camera(db, college_id, sess.camera_id)
    return capture_proxied_preview_frame(db, session_obj=sess, camera=cam)
