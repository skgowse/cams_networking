from datetime import date, datetime, time

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    AttendancePredictionStatus,
    AttendanceSessionStatus,
    BiometricConsentStatus,
    CorrectionRequestStatus,
    EcapSubmissionStatus,
    FacultyDecisionStatus,
)


class TimetableVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "timetable_versions"
    __table_args__ = (
        UniqueConstraint(
            "department_id", "academic_year_id", "version_number", name="uq_tt_version"
        ),
    )

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    academic_year_id: Mapped[str] = mapped_column(
        ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class Period(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "periods"
    __table_args__ = (UniqueConstraint("department_id", "period_number", name="uq_dept_period"),)

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    period_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(50), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)


class TimetableEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "timetable"
    __table_args__ = (
        UniqueConstraint(
            "timetable_version_id", "day_of_week", "period_id", "section_id", name="uq_tt_sec_slot"
        ),
        UniqueConstraint(
            "timetable_version_id",
            "day_of_week",
            "period_id",
            "classroom_id",
            name="uq_tt_room_slot",
        ),
    )

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timetable_version_id: Mapped[str] = mapped_column(
        ForeignKey("timetable_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    period_id: Mapped[str] = mapped_column(
        ForeignKey("periods.id", ondelete="RESTRICT"), nullable=False
    )
    section_id: Mapped[str] = mapped_column(
        ForeignKey("sections.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False
    )
    faculty_id: Mapped[str] = mapped_column(
        ForeignKey("faculty.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    classroom_id: Mapped[str] = mapped_column(
        ForeignKey("classrooms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ModelVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("name", "version_tag", name="uq_model_name_version"),)

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(50), nullable=False)
    detector_backend: Mapped[str] = mapped_column(String(80), nullable=False)
    recognizer_backend: Mapped[str] = mapped_column(String(80), nullable=False)
    present_threshold: Mapped[float] = mapped_column(Float, default=0.78, nullable=False)
    review_threshold: Mapped[float] = mapped_column(Float, default=0.55, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BiometricConsent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "biometric_consents"

    student_id: Mapped[str] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consent_version: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[BiometricConsentStatus] = mapped_column(
        Enum(BiometricConsentStatus, native_enum=False, length=40),
        default=BiometricConsentStatus.PENDING,
        nullable=False,
    )
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudentFaceTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "student_face_templates"

    student_id: Mapped[str] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_version_id: Mapped[str] = mapped_column(
        ForeignKey("model_versions.id", ondelete="RESTRICT"), nullable=False
    )
    encrypted_embedding: Mapped[str] = mapped_column(Text, nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AttendanceSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "attendance_sessions"
    __table_args__ = (
        UniqueConstraint("timetable_entry_id", "session_date", name="uq_session_tt_date"),
    )

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timetable_entry_id: Mapped[str] = mapped_column(
        ForeignKey("timetable.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    section_id: Mapped[str] = mapped_column(
        ForeignKey("sections.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    assigned_faculty_id: Mapped[str] = mapped_column(
        ForeignKey("faculty.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    classroom_id: Mapped[str] = mapped_column(
        ForeignKey("classrooms.id", ondelete="RESTRICT"), nullable=False
    )
    camera_id: Mapped[str | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"))
    model_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_versions.id", ondelete="SET NULL")
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[AttendanceSessionStatus] = mapped_column(
        Enum(AttendanceSessionStatus, native_enum=False, length=40),
        default=AttendanceSessionStatus.GENERATED,
        nullable=False,
        index=True,
    )
    ai_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ecap_posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    records: Mapped[list["AttendanceRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class AttendanceRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("session_id", "student_id", name="uq_rec_sess_stu"),)

    session_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[str] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ai_status: Mapped[AttendancePredictionStatus] = mapped_column(
        Enum(AttendancePredictionStatus, native_enum=False, length=30),
        default=AttendancePredictionStatus.NEEDS_REVIEW,
        nullable=False,
    )
    ai_confidence: Mapped[float | None] = mapped_column(Float)
    ai_frames_matched: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    faculty_status: Mapped[FacultyDecisionStatus | None] = mapped_column(
        Enum(FacultyDecisionStatus, native_enum=False, length=30)
    )
    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(String(500))

    session: Mapped["AttendanceSession"] = relationship(back_populates="records")


class AttendanceEvidence(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "attendance_evidence"

    record_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    frame_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bounding_box_json: Mapped[dict | None] = mapped_column(JSON)
    object_storage_key: Mapped[str | None] = mapped_column(String(500))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AttendanceReview(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "attendance_reviews"

    session_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    changes_summary_json: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AttendanceApproval(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "attendance_approvals"
    __table_args__ = (UniqueConstraint("session_id", name="uq_approval_session"),)

    session_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_faculty_id: Mapped[str] = mapped_column(
        ForeignKey("faculty.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    present_count: Mapped[int] = mapped_column(Integer, nullable=False)
    absent_count: Mapped[int] = mapped_column(Integer, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class EcapSubmission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ecap_submissions"

    session_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    approval_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_approvals.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    adapter_mode: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[EcapSubmissionStatus] = mapped_column(
        Enum(EcapSubmissionStatus, native_enum=False, length=30),
        default=EcapSubmissionStatus.PENDING,
        nullable=False,
        index=True,
    )
    external_reference_id: Mapped[str | None] = mapped_column(String(150), index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    submitted_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CorrectionRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "correction_requests"

    record_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requested_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    requested_status: Mapped[FacultyDecisionStatus] = mapped_column(
        Enum(FacultyDecisionStatus, native_enum=False, length=30), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[CorrectionRequestStatus] = mapped_column(
        Enum(CorrectionRequestStatus, native_enum=False, length=30),
        default=CorrectionRequestStatus.PENDING,
        nullable=False,
    )
