from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

import cv2
import numpy as np

from app.core.config import get_settings

_YUNET_MODEL_PATH = Path(__file__).resolve().parent / "models" / "face_detection_yunet_2023mar.onnx"
_SFACE_MODEL_PATH = (
    Path(__file__).resolve().parent / "models" / "face_recognition_sface_2021dec.onnx"
)


@dataclass(frozen=True)
class ClassroomRoi:
    """Normalized [0..1] seating region of interest to exclude ceiling fans & wall posters."""

    left: float = 0.0
    top: float = 0.0
    right: float = 1.0
    bottom: float = 1.0


@dataclass(frozen=True)
class DetectedFace:
    x: int
    y: int
    w: int
    h: int
    det_score: float
    embedding: list[float] | None = None
    source_tile: str = "full"


_ORT_LOCK = Lock()
_YUNET_SESSION: Any = None
_YUNET_FAILED = False
_SFACE_SESSION: Any = None
_SFACE_FAILED = False


def _create_ort_session(model_path: Path):
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.log_severity_level = 3
    return ort.InferenceSession(
        str(model_path), sess_options=opts, providers=["CPUExecutionProvider"]
    )


def _get_yunet_session():
    global _YUNET_SESSION, _YUNET_FAILED
    if _YUNET_SESSION is not None:
        return _YUNET_SESSION
    if _YUNET_FAILED or not _YUNET_MODEL_PATH.exists():
        return None
    with _ORT_LOCK:
        if _YUNET_SESSION is not None:
            return _YUNET_SESSION
        try:
            _YUNET_SESSION = _create_ort_session(_YUNET_MODEL_PATH)
            return _YUNET_SESSION
        except Exception:
            _YUNET_FAILED = True
            return None


def _get_sface_session():
    global _SFACE_SESSION, _SFACE_FAILED
    if _SFACE_SESSION is not None:
        return _SFACE_SESSION
    if _SFACE_FAILED or not _SFACE_MODEL_PATH.exists():
        return None
    with _ORT_LOCK:
        if _SFACE_SESSION is not None:
            return _SFACE_SESSION
        try:
            _SFACE_SESSION = _create_ort_session(_SFACE_MODEL_PATH)
            return _SFACE_SESSION
        except Exception:
            _SFACE_FAILED = True
            return None


def _compute_iou(box_a: DetectedFace, box_b: DetectedFace) -> float:
    ax1, ay1, ax2, ay2 = box_a.x, box_a.y, box_a.x + box_a.w, box_a.y + box_a.h
    bx1, by1, bx2, by2 = box_b.x, box_b.y, box_b.x + box_b.w, box_b.y + box_b.h
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter == 0:
        return 0.0
    area_a = max(1, box_a.w * box_a.h)
    area_b = max(1, box_b.w * box_b.h)
    return inter / float(area_a + area_b - inter)


def _nms_faces(faces: list[DetectedFace], iou_threshold: float = 0.40) -> list[DetectedFace]:
    ordered = sorted(faces, key=lambda f: f.det_score, reverse=True)
    kept: list[DetectedFace] = []
    for cand in ordered:
        if all(_compute_iou(cand, k) < iou_threshold for k in kept):
            kept.append(cand)
    return kept


def _build_tiles(
    roi_w: int, roi_h: int, grid: str, overlap: float = 0.22
) -> list[tuple[str, int, int, int, int]]:
    if grid == "1x1":
        return [("full", 0, 0, roi_w, roi_h)]
    cols, rows = (3, 2) if grid == "3x2" else (2, 2)
    tile_w = max(1, int(roi_w / (cols - (cols - 1) * overlap)))
    tile_h = max(1, int(roi_h / (rows - (rows - 1) * overlap)))
    step_x = max(1, int(tile_w * (1.0 - overlap)))
    step_y = max(1, int(tile_h * (1.0 - overlap)))

    tiles: list[tuple[str, int, int, int, int]] = []
    for r in range(rows):
        y1 = min(r * step_y, max(0, roi_h - tile_h))
        y2 = min(roi_h, y1 + tile_h)
        for c in range(cols):
            x1 = min(c * step_x, max(0, roi_w - tile_w))
            x2 = min(roi_w, x1 + tile_w)
            tiles.append((f"r{r + 1}c{c + 1}", x1, y1, x2, y2))
    return tiles


def _extract_face_embedding(
    tile_bgr: np.ndarray,
    gray_img: np.ndarray,
    x: int,
    y: int,
    w: int,
    h: int,
    sface_session: Any = None,
) -> list[float] | None:
    h_img, w_img = gray_img.shape[:2]
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(w_img, x + w)
    y2 = min(h_img, y + h)
    if x2 <= x1 or y2 <= y1:
        return None

    if sface_session is not None:
        crop_bgr = tile_bgr[y1:y2, x1:x2]
        if crop_bgr.size > 0:
            resized = cv2.resize(crop_bgr, (112, 112), interpolation=cv2.INTER_LINEAR)
            blob = (resized.astype(np.float32) - 127.5) / 128.0
            blob = np.transpose(blob, (2, 0, 1))[None, ...]
            vec = sface_session.run(None, {"data": blob})[0][0]
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                return [round(float(v), 5) for v in (vec / norm).tolist()]

    crop = gray_img[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    vec = cv2.resize(crop, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32).flatten()
    norm = float(np.linalg.norm(vec))
    if norm <= 0:
        return None
    return [round(float(v), 5) for v in (vec / norm).tolist()]


def _yunet_detect_tile(
    session: Any,
    tile_bgr: np.ndarray,
    *,
    offset_x: int,
    offset_y: int,
    tile_name: str,
    min_det_score: float,
    full_img_width: int,
    sface_session: Any = None,
) -> list[DetectedFace]:
    th, tw = tile_bgr.shape[:2]
    input_size = 640
    scale = min(input_size / float(tw), input_size / float(th))
    new_w = max(1, int(round(tw * scale)))
    new_h = max(1, int(round(th * scale)))
    resized = cv2.resize(tile_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

    canvas = np.zeros((input_size, input_size, 3), dtype=np.float32)
    canvas[:new_h, :new_w, :] = resized.astype(np.float32)
    blob = np.transpose(canvas, (2, 0, 1))[None, ...]  # (1, 3, 640, 640) BGR float32

    outputs = session.run(None, {"input": blob})
    # Outputs order: cls_8, cls_16, cls_32, obj_8, obj_16, obj_32, bbox_8, bbox_16, bbox_32, ...
    strides = (8, 16, 32)
    gray = cv2.cvtColor(tile_bgr, cv2.COLOR_BGR2GRAY)
    faces: list[DetectedFace] = []

    for idx, stride in enumerate(strides):
        cls_scores = outputs[idx][0, :, 0]
        obj_scores = outputs[idx + 3][0, :, 0]
        bboxes = outputs[idx + 6][0]

        scores = np.sqrt(np.clip(cls_scores, 0.0, 1.0) * np.clip(obj_scores, 0.0, 1.0))
        keep_mask = scores >= min_det_score
        if not np.any(keep_mask):
            continue

        grid_dim = input_size // stride
        cols_arr, rows_arr = np.meshgrid(np.arange(grid_dim), np.arange(grid_dim))
        anchors = np.stack([cols_arr.ravel(), rows_arr.ravel()], axis=1)

        sel_scores = scores[keep_mask]
        sel_bboxes = bboxes[keep_mask]
        sel_anchors = anchors[keep_mask]

        cx = (sel_anchors[:, 0] + sel_bboxes[:, 0]) * stride / scale
        cy = (sel_anchors[:, 1] + sel_bboxes[:, 1]) * stride / scale
        bw = np.exp(np.clip(sel_bboxes[:, 2], -10.0, 10.0)) * stride / scale
        bh = np.exp(np.clip(sel_bboxes[:, 3], -10.0, 10.0)) * stride / scale

        x1s = cx - bw / 2.0
        y1s = cy - bh / 2.0

        for k in range(len(sel_scores)):
            w_box = max(1, int(round(float(bw[k]))))
            h_box = max(1, int(round(float(bh[k]))))
            # Exclude giant poster false-positives (> 22% of full frame width)
            if w_box > full_img_width * 0.22:
                continue
            x_loc = int(round(float(x1s[k])))
            y_loc = int(round(float(y1s[k])))
            faces.append(
                DetectedFace(
                    x=offset_x + x_loc,
                    y=offset_y + y_loc,
                    w=w_box,
                    h=h_box,
                    det_score=round(float(sel_scores[k]), 4),
                    embedding=_extract_face_embedding(
                        tile_bgr, gray, x_loc, y_loc, w_box, h_box, sface_session=sface_session
                    ),
                    source_tile=tile_name,
                )
            )
    return _nms_faces(faces, iou_threshold=0.35)


def detect_faces_tiled(
    frame_bgr: np.ndarray,
    *,
    roi: ClassroomRoi | None = None,
    tile_grid: str = "2x2",
    min_det_score: float = 0.42,
    detector_mode: str | None = None,
    extract_embeddings: bool = True,
) -> tuple[list[DetectedFace], str, tuple[int, int, int, int]]:
    """Detect student faces inside a classroom ROI using overlapping high-res tiles.

    Returns (faces, detector_backend_name, roi_pixel_box).
    """
    h_img, w_img = frame_bgr.shape[:2]
    r = roi or ClassroomRoi()
    rx1 = max(0, min(w_img - 1, int(w_img * r.left)))
    ry1 = max(0, min(h_img - 1, int(h_img * r.top)))
    rx2 = max(rx1 + 1, min(w_img, int(w_img * r.right)))
    ry2 = max(ry1 + 1, min(h_img, int(h_img * r.bottom)))

    roi_crop = frame_bgr[ry1:ry2, rx1:rx2]
    roi_h, roi_w = roi_crop.shape[:2]
    tiles = _build_tiles(roi_w, roi_h, tile_grid)

    mode = detector_mode or get_settings().AI_FACE_DETECTOR_MODE
    yunet_sess = None if mode == "fallback" else _get_yunet_session()
    sface_sess = (
        None if (mode == "fallback" or not extract_embeddings) else _get_sface_session()
    )

    raw_faces: list[DetectedFace] = []
    if yunet_sess is not None:
        backend_name = (
            f"yunet_sface_tiled_{tile_grid}"
            if sface_sess is not None
            else f"yunet_onnx_tiled_{tile_grid}"
        )
        for tile_name, tx1, ty1, tx2, ty2 in tiles:
            tile_img = roi_crop[ty1:ty2, tx1:tx2]
            if tile_img.size == 0:
                continue
            raw_faces.extend(
                _yunet_detect_tile(
                    yunet_sess,
                    tile_img,
                    offset_x=rx1 + tx1,
                    offset_y=ry1 + ty1,
                    tile_name=tile_name,
                    min_det_score=min_det_score,
                    full_img_width=w_img,
                    sface_session=sface_sess,
                )
            )
    else:
        backend_name = f"fallback_no_detector_tiled_{tile_grid}"

    deduped = _nms_faces(raw_faces, iou_threshold=0.40)
    return deduped, backend_name, (rx1, ry1, rx2, ry2)
