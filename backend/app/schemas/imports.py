from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import DuplicateStrategy, ImportCategory, ImportErrorCode, ImportJobStatus


class ImportFieldSpec(BaseModel):
    key: str
    label: str
    required: bool
    description: str
    aliases: list[str]
    example: str


class ImportCategoryMetadata(BaseModel):
    category: ImportCategory
    label: str
    description: str
    fields: list[ImportFieldSpec]


class ImportMappingSaveRequest(BaseModel):
    category: ImportCategory
    profile_name: str = Field(min_length=2, max_length=120)
    column_mapping: dict[str, str]
    is_default: bool = False


class ImportMappingRead(BaseModel):
    id: str
    college_id: str
    category: ImportCategory
    profile_name: str
    column_mapping_json: dict[str, str]
    is_default: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ImportMappingApplyRequest(BaseModel):
    column_mapping: dict[str, str]
    duplicate_strategy: DuplicateStrategy = DuplicateStrategy.SKIP
    save_profile_name: str | None = Field(default=None, min_length=2, max_length=120)
    set_as_default: bool = False


class ImportErrorRead(BaseModel):
    id: str
    row_number: int
    field_name: str | None = None
    error_code: ImportErrorCode
    error_message: str
    raw_row_json: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class ImportRowPreviewItem(BaseModel):
    row_number: int
    status: str  # valid | invalid | skip | update
    planned_action: str  # create | update | skip | error
    mapped_data: dict[str, Any]
    errors: list[str] = Field(default_factory=list)


class ImportValidationResponse(BaseModel):
    job_id: str
    status: ImportJobStatus
    duplicate_strategy: DuplicateStrategy
    total_rows: int
    valid_rows: int
    invalid_rows: int
    create_count: int
    update_count: int
    skip_count: int
    preview_rows: list[ImportRowPreviewItem]
    errors: list[ImportErrorRead]


class ImportConfirmRequest(BaseModel):
    confirm_import: bool = True
    duplicate_strategy: DuplicateStrategy | None = None


class ImportJobRead(BaseModel):
    id: str
    college_id: str
    uploaded_by_user_id: str
    category: ImportCategory
    status: ImportJobStatus
    duplicate_strategy: DuplicateStrategy
    column_mapping_json: dict[str, str] | None = None
    total_rows: int
    valid_rows: int
    invalid_rows: int
    created_count: int
    updated_count: int
    skipped_count: int
    failed_count: int
    summary_json: dict[str, Any] | None = None
    rollback_available: bool
    started_at: datetime | None = None
    completed_at: datetime | None = None
    rolled_back_at: datetime | None = None
    created_at: datetime
    original_filename: str | None = None
    file_format: str | None = None
    detected_headers: list[str] = Field(default_factory=list)
    preview_raw_rows: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ImportHistoryItemRead(BaseModel):
    id: str
    job_id: str
    event_type: str
    target_table: str | None = None
    target_record_id: str | None = None
    action: str
    before_state_json: dict[str, Any] | None = None
    after_state_json: dict[str, Any] | None = None
    rolled_back: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ImportRollbackResponse(BaseModel):
    job_id: str
    status: ImportJobStatus
    reverted_created: int
    restored_updated: int
    message: str
