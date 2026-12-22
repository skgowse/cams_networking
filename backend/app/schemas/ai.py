from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AttendancePredictionStatus,
    AttendanceSessionStatus,
    BiometricConsentStatus,
)


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ModelVersionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    version_tag: str = Field(min_length=2, max_length=50)
    detector_backend: str = Field(min_length=2, max_length=80)
    recognizer_backend: str = Field(min_length=2, max_length=80)
    present_threshold: float = Field(default=0.78, ge=0.5, le=0.99)
    review_threshold: float = Field(default=0.55, ge=0.2, le=0.95)
    is_active: bool = True


class ModelVersionRead(ORMBase):
    id: str
    name: str
    version_tag: str
    detector_backend: str
    recognizer_backend: str
    present_threshold: float
    review_threshold: float
    is_active: bool
    created_at: datetime


class BiometricConsentUpdateRequest(BaseModel):
    consent_version: str = Field(default="v1.0", max_length=30)
    status: BiometricConsentStatus


class BiometricConsentRead(ORMBase):
    id: str
    student_id: str
    consent_version: str
    status: BiometricConsentStatus
    consented_at: datetime | None
    revoked_at: datetime | None


class FaceTemplateEnrollRequest(BaseModel):
    model_version_id: str | None = None
    embedding: list[float] = Field(min_length=4, max_length=2048)
    quality_score: float = Field(ge=0.0, le=1.0)


class FaceTemplateRead(ORMBase):
    """Sanitized template view: never exposes encrypted or plaintext biometric vectors."""

    id: str
    student_id: str
    model_version_id: str
    quality_score: float
    is_active: bool
    created_at: datetime


class FrameObservationInput(BaseModel):
    frame_index: int = Field(ge=0)
    brightness_score: float = Field(default=0.8, ge=0.0, le=1.0)
    blur_score: float = Field(default=0.85, ge=0.0, le=1.0)
    face_quality_score: float = Field(default=0.85, ge=0.0, le=1.0)
    probe_embedding: list[float] | None = None
    bounding_box: dict | None = None
    face_embeddings: list[list[float]] = Field(default_factory=list)
    face_boxes: list[dict] = Field(default_factory=list)


class ProcessPeriodAttendanceRequest(BaseModel):
    timetable_entry_id: str
    camera_id: str
    session_date: date
    sample_count: int = Field(default=4, ge=1, le=30)
    observations: list[FrameObservationInput] = Field(default_factory=list)


class GeneratedAttendanceRecordRead(BaseModel):
    record_id: str
    student_id: str
    ai_status: AttendancePredictionStatus
    ai_confidence: float | None
    ai_frames_matched: int
    faculty_status: str | None


class GeneratedAttendanceSessionRead(BaseModel):
    session_id: str
    college_id: str
    timetable_entry_id: str
    session_date: date
    status: AttendanceSessionStatus
    model_version_tag: str
    ai_can_submit_to_ecap: bool = False
    records: list[GeneratedAttendanceRecordRead]


class EvaluationScenarioRequest(BaseModel):
    present_threshold: float = Field(default=0.78, ge=0.5, le=0.99)
    review_threshold: float = Field(default=0.55, ge=0.2, le=0.95)
    min_frames_for_present: int = Field(default=3, ge=2, le=10)
    enrolled_templates: dict[str, list[float]]
    ground_truth_present: list[str]
    observations: list[FrameObservationInput]


class VideoSampleFrameRead(BaseModel):
    frame_index: int
    timestamp_sec: float
    brightness_score: float
    blur_score: float
    quality_passed: bool
    faces_detected: int
    bounding_boxes: list[dict]
    preview_data_url: str | None = None


class VideoTestResultRead(BaseModel):
    filename: str
    file_size_bytes: int
    width: int
    height: int
    fps: float
    total_frames: int
    duration_sec: float
    detector_backend: str
    sampled_frames: list[VideoSampleFrameRead]
    total_faces_detected: int
    dry_run: bool
    generated_session: GeneratedAttendanceSessionRead | None = None
