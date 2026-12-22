from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AttendanceSessionStatus,
    CorrectionRequestStatus,
    EcapSubmissionStatus,
    FacultyDecisionStatus,
)


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RecordDecisionInput(BaseModel):
    student_id: str
    faculty_status: FacultyDecisionStatus
    review_note: str | None = Field(default=None, max_length=500)


class SaveDraftRequest(BaseModel):
    decisions: list[RecordDecisionInput] = Field(min_length=1)


class ApproveAttendanceRequest(BaseModel):
    confirm_approval: bool
    confirmation_note: str | None = Field(default=None, max_length=500)


class ApprovalRead(ORMBase):
    id: str
    session_id: str
    approved_by_faculty_id: str
    approved_by_user_id: str
    present_count: int
    absent_count: int
    approved_at: datetime


class SubmitEcapRequest(BaseModel):
    simulate_failure: bool = False


class EcapSubmissionRead(ORMBase):
    id: str
    session_id: str
    approval_id: str
    idempotency_key: str
    adapter_mode: str
    status: EcapSubmissionStatus
    external_reference_id: str | None
    attempt_count: int
    error_message: str | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    simulated: bool = True
    session_status: AttendanceSessionStatus | None = None


class CorrectionRequestCreate(BaseModel):
    requested_status: FacultyDecisionStatus
    reason: str = Field(min_length=5, max_length=1000)


class CorrectionRequestResolve(BaseModel):
    decision: CorrectionRequestStatus  # APPROVED | REJECTED


class CorrectionRequestRead(ORMBase):
    id: str
    record_id: str
    requested_by_user_id: str
    requested_status: FacultyDecisionStatus
    reason: str
    status: CorrectionRequestStatus
    created_at: datetime
