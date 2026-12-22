from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DuplicateStrategy, ImportCategory, ImportErrorCode, ImportJobStatus


class ImportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "import_jobs"

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category: Mapped[ImportCategory] = mapped_column(
        Enum(ImportCategory, native_enum=False, length=40), nullable=False, index=True
    )
    status: Mapped[ImportJobStatus] = mapped_column(
        Enum(ImportJobStatus, native_enum=False, length=30),
        default=ImportJobStatus.UPLOADED,
        nullable=False,
        index=True,
    )
    duplicate_strategy: Mapped[DuplicateStrategy] = mapped_column(
        Enum(DuplicateStrategy, native_enum=False, length=20),
        default=DuplicateStrategy.SKIP,
        nullable=False,
    )
    selected_mapping_id: Mapped[str | None] = mapped_column(
        ForeignKey("import_mappings.id", ondelete="SET NULL")
    )
    column_mapping_json: Mapped[dict | None] = mapped_column(JSON)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary_json: Mapped[dict | None] = mapped_column(JSON)
    rollback_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    files: Mapped[list["ImportFile"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    errors: Mapped[list["ImportError"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    history_entries: Mapped[list["ImportHistory"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class ImportFile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "import_files"

    job_id: Mapped[str] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(20), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(150))
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    column_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    detected_headers_json: Mapped[list | None] = mapped_column(JSON)
    raw_rows_json: Mapped[list | None] = mapped_column(JSON)

    job: Mapped["ImportJob"] = relationship(back_populates="files")


class ImportMapping(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "import_mappings"
    __table_args__ = (
        UniqueConstraint("college_id", "category", "profile_name", name="uq_import_map_profile"),
    )

    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[ImportCategory] = mapped_column(
        Enum(ImportCategory, native_enum=False, length=40), nullable=False, index=True
    )
    profile_name: Mapped[str] = mapped_column(String(120), nullable=False)
    column_mapping_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class ImportError(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "import_errors"

    job_id: Mapped[str] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    field_name: Mapped[str | None] = mapped_column(String(100))
    error_code: Mapped[ImportErrorCode] = mapped_column(
        Enum(ImportErrorCode, native_enum=False, length=40), nullable=False
    )
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_row_json: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    job: Mapped["ImportJob"] = relationship(back_populates="errors")


class ImportHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "import_history"

    job_id: Mapped[str] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    college_id: Mapped[str] = mapped_column(
        ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    target_table: Mapped[str | None] = mapped_column(String(80), index=True)
    target_record_id: Mapped[str | None] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    before_state_json: Mapped[dict | None] = mapped_column(JSON)
    after_state_json: Mapped[dict | None] = mapped_column(JSON)
    rolled_back: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    job: Mapped["ImportJob"] = relationship(back_populates="history_entries")
