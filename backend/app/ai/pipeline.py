import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from app.models.enums import AttendancePredictionStatus


@dataclass(frozen=True)
class FrameQualityReport:
    passed: bool
    brightness_score: float
    blur_score: float
    reason: str | None = None


@dataclass(frozen=True)
class FrameObservation:
    """Single frame observation produced by detector + recognizer stages."""

    frame_index: int
    captured_at: datetime
    brightness_score: float
    blur_score: float
    face_quality_score: float
    probe_embedding: list[float] | None = None
    bounding_box: dict | None = None
    face_embeddings: list[list[float]] | None = None
    face_boxes: list[dict] | None = None


@dataclass(frozen=True)
class TemporalRuleConfig:
    present_threshold: float = 0.78
    review_threshold: float = 0.55
    min_frames_for_present: int = 3
    min_face_quality: float = 0.40
    min_brightness: float = 0.25
    min_blur_score: float = 0.30


@dataclass(frozen=True)
class StudentPrediction:
    student_id: str
    ai_status: AttendancePredictionStatus
    confidence: float
    frames_matched: int
    reason: str
    evidence_frames: list[dict]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if len(vec_a) != len(vec_b) or len(vec_a) == 0:
        raise ValueError("Embedding vectors must be non-empty and of equal dimension")
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def assess_frame_quality(
    brightness_score: float,
    blur_score: float,
    config: TemporalRuleConfig,
) -> FrameQualityReport:
    if brightness_score < config.min_brightness:
        return FrameQualityReport(
            passed=False,
            brightness_score=brightness_score,
            blur_score=blur_score,
            reason="Low-light frame rejected by quality gate",
        )
    if blur_score < config.min_blur_score:
        return FrameQualityReport(
            passed=False,
            brightness_score=brightness_score,
            blur_score=blur_score,
            reason="Motion blur / poor focus rejected by quality gate",
        )
    return FrameQualityReport(passed=True, brightness_score=brightness_score, blur_score=blur_score)


def match_probe_to_enrolled(
    probe: Sequence[float],
    enrolled_templates: dict[str, list[Sequence[float]]],
) -> tuple[str | None, float]:
    best_student: str | None = None
    best_score = 0.0
    for student_id, vectors in enrolled_templates.items():
        for vec in vectors:
            if len(vec) != len(probe):
                continue
            score = cosine_similarity(probe, vec)
            if score > best_score:
                best_score = score
                best_student = student_id
    return best_student, best_score


def match_frame_hungarian(
    probes: Sequence[Sequence[float]],
    enrolled_templates: dict[str, list[Sequence[float]]],
) -> list[tuple[int, str, float]]:
    """Optimal 1-to-1 assignment of detected faces in one frame to enrolled students."""
    if not probes or not enrolled_templates:
        return []
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    student_ids = sorted(enrolled_templates.keys())
    sim = np.zeros((len(student_ids), len(probes)), dtype=np.float64)
    for i, sid in enumerate(student_ids):
        vectors = enrolled_templates[sid]
        for j, probe in enumerate(probes):
            best = 0.0
            for vec in vectors:
                if len(vec) == len(probe):
                    best = max(best, cosine_similarity(probe, vec))
            sim[i, j] = best
    row_ind, col_ind = linear_sum_assignment(-sim)
    return [
        (int(col), student_ids[int(row)], float(sim[row, col]))
        for row, col in zip(row_ind, col_ind, strict=True)
        if sim[row, col] > 0.0
    ]


def run_temporal_attendance_pipeline(
    *,
    roster_student_ids: list[str],
    alternative_verification_ids: set[str],
    enrolled_templates: dict[str, list[Sequence[float]]],
    observations: list[FrameObservation],
    config: TemporalRuleConfig | None = None,
) -> list[StudentPrediction]:
    """Separates frame quality, identity matching, and multi-frame temporal decision.

    Never marks a student PRESENT from a single frame, and routes uncertain or
    alternative-verification students to NEEDS_REVIEW.
    """
    cfg = config or TemporalRuleConfig()
    matches_by_student: dict[str, list[tuple[float, FrameObservation]]] = defaultdict(list)

    for obs in observations:
        q_report = assess_frame_quality(obs.brightness_score, obs.blur_score, cfg)
        if not q_report.passed:
            continue
        if obs.face_quality_score < cfg.min_face_quality:
            continue

        if obs.face_embeddings:
            assignments = match_frame_hungarian(obs.face_embeddings, enrolled_templates)
            for face_idx, student_id, similarity in assignments:
                box = (
                    obs.face_boxes[face_idx]
                    if obs.face_boxes and face_idx < len(obs.face_boxes)
                    else obs.bounding_box
                )
                matched_obs = FrameObservation(
                    frame_index=obs.frame_index,
                    captured_at=obs.captured_at,
                    brightness_score=obs.brightness_score,
                    blur_score=obs.blur_score,
                    face_quality_score=obs.face_quality_score,
                    probe_embedding=obs.face_embeddings[face_idx],
                    bounding_box=box,
                )
                matches_by_student[student_id].append((similarity, matched_obs))
            continue

        if not obs.probe_embedding:
            continue
        student_id, similarity = match_probe_to_enrolled(obs.probe_embedding, enrolled_templates)
        if student_id is not None:
            matches_by_student[student_id].append((similarity, obs))

    predictions: list[StudentPrediction] = []
    for student_id in roster_student_ids:
        if student_id in alternative_verification_ids:
            predictions.append(
                StudentPrediction(
                    student_id=student_id,
                    ai_status=AttendancePredictionStatus.NEEDS_REVIEW,
                    confidence=0.0,
                    frames_matched=0,
                    reason="Alternative manual verification enabled for student",
                    evidence_frames=[],
                )
            )
            continue

        if student_id not in enrolled_templates or not enrolled_templates[student_id]:
            predictions.append(
                StudentPrediction(
                    student_id=student_id,
                    ai_status=AttendancePredictionStatus.NEEDS_REVIEW,
                    confidence=0.0,
                    frames_matched=0,
                    reason="No active consented biometric template enrolled",
                    evidence_frames=[],
                )
            )
            continue

        stu_matches = matches_by_student.get(student_id, [])
        high_conf = [(s, o) for s, o in stu_matches if s >= cfg.present_threshold]
        review_conf = [(s, o) for s, o in stu_matches if s >= cfg.review_threshold]

        if len(high_conf) >= cfg.min_frames_for_present:
            avg_conf = sum(s for s, _ in high_conf) / len(high_conf)
            evidence = [
                {
                    "frame_timestamp": o.captured_at,
                    "confidence": round(s, 4),
                    "bounding_box_json": o.bounding_box,
                }
                for s, o in high_conf[:5]
            ]
            predictions.append(
                StudentPrediction(
                    student_id=student_id,
                    ai_status=AttendancePredictionStatus.PRESENT,
                    confidence=round(avg_conf, 4),
                    frames_matched=len(high_conf),
                    reason=f"Confirmed across {len(high_conf)} quality frames",
                    evidence_frames=evidence,
                )
            )
        elif len(review_conf) >= 1:
            best_score, best_obs = max(review_conf, key=lambda item: item[0])
            predictions.append(
                StudentPrediction(
                    student_id=student_id,
                    ai_status=AttendancePredictionStatus.NEEDS_REVIEW,
                    confidence=round(best_score, 4),
                    frames_matched=len(review_conf),
                    reason=(
                        "Uncertain match or insufficient multi-frame confirmation; "
                        "routed to NEEDS_REVIEW"
                    ),
                    evidence_frames=[
                        {
                            "frame_timestamp": best_obs.captured_at,
                            "confidence": round(best_score, 4),
                            "bounding_box_json": best_obs.bounding_box,
                        }
                    ],
                )
            )
        else:
            best_low = max((s for s, _ in stu_matches), default=0.0)
            predictions.append(
                StudentPrediction(
                    student_id=student_id,
                    ai_status=AttendancePredictionStatus.ABSENT,
                    confidence=round(best_low, 4),
                    frames_matched=0,
                    reason="No reliable match detected across sampled period frames",
                    evidence_frames=[],
                )
            )

    return predictions


def evaluate_predictions(
    *,
    ground_truth_present: set[str],
    predictions: list[StudentPrediction],
) -> dict:
    """Computes precision, recall, FPR, FNR, and uncertain routing rate for model QA."""
    tp = fp = fn = tn = needs_review = 0
    for pred in predictions:
        is_actually_present = pred.student_id in ground_truth_present
        if pred.ai_status == AttendancePredictionStatus.NEEDS_REVIEW:
            needs_review += 1
            continue
        if pred.ai_status == AttendancePredictionStatus.PRESENT:
            if is_actually_present:
                tp += 1
            else:
                fp += 1
        else:
            if is_actually_present:
                fn += 1
            else:
                tn += 1

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 1.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 1.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else 0.0
    total = len(predictions) or 1
    return {
        "total_students": len(predictions),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "true_negatives": tn,
        "needs_review_count": needs_review,
        "uncertain_rate": round(needs_review / total, 4),
        "precision": precision,
        "recall": recall,
        "false_positive_rate": fpr,
        "timestamp": datetime.now(UTC).isoformat(),
    }
