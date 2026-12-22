import base64
import os
import tempfile
from dataclasses import dataclass
from datetime import date

import cv2
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.ai.detector import ClassroomRoi, detect_faces_tiled
from app.ai.pipeline import TemporalRuleConfig, assess_frame_quality
from app.ai.service import process_period_attendance_with_ai
from app.core.config import get_settings
from app.schemas.ai import (
    FrameObservationInput,
    ProcessPeriodAttendanceRequest,
    VideoSampleFrameRead,
    VideoTestResultRead,
)
from app.services.audit import record_audit_log

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


@dataclass
class _ExtractedFrame:
    frame_index: int
    timestamp_sec: float
    brightness_score: float
    blur_score: float
    quality_passed: bool
    faces_detected: int
    bounding_boxes: list[dict]
    preview_data_url: str | None
    probe_embedding: list[float] | None
    face_embeddings: list[list[float]]


def analyze_uploaded_cctv_video(
    db: Session,
    *,
    college_id: str,
    actor_user_id: str,
    filename: str,
    raw_bytes: bytes,
    sample_count: int = 5,
    dry_run: bool = True,
    camera_id: str | None = None,
    timetable_entry_id: str | None = None,
    session_date: date | None = None,
    tile_grid: str = "2x2",
    roi_top_pct: float = 0.20,
    roi_bottom_pct: float = 1.0,
    roi_left_pct: float = 0.0,
    roi_right_pct: float = 1.0,
    min_det_score: float = 0.42,
    detector_mode: str | None = None,
) -> VideoTestResultRead:
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded video file is empty."
        )
    max_bytes = get_settings().VIDEO_TEST_MAX_BYTES
    if len(raw_bytes) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Video exceeds {max_mb} MB limit for test uploads.",
        )

    ext = os.path.splitext(filename or "sample.mp4")[1].lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported video format. Allowed: .mp4, .avi, .mov, .mkv, .webm",
        )

    if tile_grid not in {"1x1", "2x2", "3x2"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="tile_grid must be one of: 1x1, 2x2, 3x2",
        )
    if roi_left_pct >= roi_right_pct or roi_top_pct >= roi_bottom_pct:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid classroom ROI bounds: left < right and top < bottom required.",
        )

    if not dry_run and (not camera_id or not timetable_entry_id or not session_date):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "camera_id, timetable_entry_id, and session_date are required when dry_run=false."
            ),
        )

    roi = ClassroomRoi(
        left=roi_left_pct,
        top=roi_top_pct,
        right=roi_right_pct,
        bottom=roi_bottom_pct,
    )
    tmp_path: str | None = None
    extracted: list[_ExtractedFrame] = []
    detector_backend = f"tiled_{tile_grid}"

    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(raw_bytes)
            tmp_path = tmp.name

        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to decode video stream. Upload a valid MP4/AVI/MOV/MKV/WEBM file.",
            )

        try:
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0) or 25.0
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

            if total_frames <= 0:
                frames_cache = []
                while len(frames_cache) < 300:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    frames_cache.append(frame)
                if not frames_cache:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Uploaded video contains zero readable frames.",
                    )
                total_frames = len(frames_cache)
                if width == 0 or height == 0:
                    height, width = frames_cache[0].shape[:2]
                indices = sorted(
                    {
                        int(i * (total_frames - 1) / max(1, sample_count - 1))
                        for i in range(min(sample_count, total_frames))
                    }
                )
                sampled_pairs = [(idx, frames_cache[idx]) for idx in indices]
            else:
                indices = sorted(
                    {
                        int(i * (total_frames - 1) / max(1, sample_count - 1))
                        for i in range(min(sample_count, total_frames))
                    }
                )
                sampled_pairs = []
                for idx in indices:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        sampled_pairs.append((idx, frame))
        finally:
            cap.release()

        if not sampled_pairs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to sample frames from uploaded video.",
            )

        duration_sec = round(total_frames / fps, 2) if fps > 0 else 0.0
        cfg = TemporalRuleConfig()

        for frame_idx, frame in sampled_pairs:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            brightness = round(min(1.0, max(0.0, float(np.mean(gray)) / 255.0)), 4)
            lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            blur = round(min(1.0, max(0.0, lap_var / 300.0)), 4)
            q_report = assess_frame_quality(brightness, blur, cfg)

            faces, detector_backend, roi_px = detect_faces_tiled(
                frame,
                roi=roi,
                tile_grid=tile_grid,
                min_det_score=min_det_score,
                detector_mode=detector_mode,
                extract_embeddings=not dry_run,
            )

            boxes: list[dict] = []
            probe_vec: list[float] | None = None
            face_vecs: list[list[float]] = []
            annotated = frame.copy()
            rx1, ry1, rx2, ry2 = roi_px
            cv2.rectangle(annotated, (rx1, ry1), (rx2 - 1, ry2 - 1), (235, 165, 35), 2)

            for i, f_det in enumerate(faces):
                boxes.append(
                    {
                        "x": f_det.x,
                        "y": f_det.y,
                        "w": f_det.w,
                        "h": f_det.h,
                        "score": f_det.det_score,
                        "tile": f_det.source_tile,
                    }
                )
                cv2.rectangle(
                    annotated,
                    (f_det.x, f_det.y),
                    (f_det.x + f_det.w, f_det.y + f_det.h),
                    (0, 210, 90),
                    2,
                )
                cv2.putText(
                    annotated,
                    f"{int(f_det.det_score * 100)}%",
                    (f_det.x, max(12, f_det.y - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.45,
                    (0, 210, 90),
                    1,
                )
                if f_det.embedding:
                    face_vecs.append(f_det.embedding)
                if i == 0:
                    probe_vec = f_det.embedding

            preview_url: str | None = None
            h_orig, w_orig = annotated.shape[:2]
            if w_orig > 640:
                scale = 640.0 / w_orig
                annotated = cv2.resize(annotated, (640, max(1, int(h_orig * scale))))
            ok_enc, jpg = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 78])
            if ok_enc:
                b64 = base64.b64encode(jpg.tobytes()).decode("ascii")
                preview_url = f"data:image/jpeg;base64,{b64}"

            extracted.append(
                _ExtractedFrame(
                    frame_index=frame_idx,
                    timestamp_sec=round(frame_idx / fps, 2) if fps > 0 else 0.0,
                    brightness_score=brightness,
                    blur_score=blur,
                    quality_passed=q_report.passed,
                    faces_detected=len(boxes),
                    bounding_boxes=boxes,
                    preview_data_url=preview_url,
                    probe_embedding=probe_vec,
                    face_embeddings=face_vecs,
                )
            )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    generated_session = None
    if not dry_run and camera_id and timetable_entry_id and session_date:
        observations = [
            FrameObservationInput(
                frame_index=item.frame_index,
                brightness_score=item.brightness_score,
                blur_score=item.blur_score,
                face_quality_score=0.85 if item.faces_detected > 0 else 0.2,
                probe_embedding=item.probe_embedding,
                bounding_box=item.bounding_boxes[0] if item.bounding_boxes else None,
                face_embeddings=item.face_embeddings,
                face_boxes=item.bounding_boxes,
            )
            for item in extracted
        ]
        generated_session = process_period_attendance_with_ai(
            db,
            college_id=college_id,
            payload=ProcessPeriodAttendanceRequest(
                timetable_entry_id=timetable_entry_id,
                camera_id=camera_id,
                session_date=session_date,
                sample_count=len(observations),
                observations=observations,
            ),
            actor_user_id=actor_user_id,
        )

    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        college_id=college_id,
        action="ai.video_test.executed",
        resource_type="video_test",
        resource_id=camera_id or college_id,
        after_state={
            "filename": os.path.basename(filename),
            "sampled_frames": len(extracted),
            "total_faces_detected": sum(f.faces_detected for f in extracted),
            "tile_grid": tile_grid,
            "dry_run": dry_run,
        },
    )
    db.commit()

    return VideoTestResultRead(
        filename=os.path.basename(filename),
        file_size_bytes=len(raw_bytes),
        width=width,
        height=height,
        fps=round(fps, 2),
        total_frames=total_frames,
        duration_sec=duration_sec,
        detector_backend=detector_backend,
        sampled_frames=[
            VideoSampleFrameRead(
                frame_index=f.frame_index,
                timestamp_sec=f.timestamp_sec,
                brightness_score=f.brightness_score,
                blur_score=f.blur_score,
                quality_passed=f.quality_passed,
                faces_detected=f.faces_detected,
                bounding_boxes=f.bounding_boxes,
                preview_data_url=f.preview_data_url,
            )
            for f in extracted
        ],
        total_faces_detected=sum(f.faces_detected for f in extracted),
        dry_run=dry_run,
        generated_session=generated_session,
    )
