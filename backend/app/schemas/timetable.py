from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AttendancePredictionStatus,
    AttendanceSessionStatus,
    FacultyDecisionStatus,
)


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PeriodCreate(BaseModel):
    department_id: str
    period_number: int = Field(ge=1, le=16)
    label: str = Field(min_length=1, max_length=50)
    start_time: time
    end_time: time


class PeriodRead(ORMBase):
    id: str
    college_id: str
    department_id: str
    period_number: int
    label: str
    start_time: time
    end_time: time


class TimetableVersionCreate(BaseModel):
    department_id: str
    academic_year_id: str
    effective_from: date
    activate: bool = True


class TimetableVersionRead(ORMBase):
    id: str
    college_id: str
    department_id: str
    academic_year_id: str
    version_number: int
    effective_from: date
    is_active: bool


class TimetableEntryCreate(BaseModel):
    timetable_version_id: str
    day_of_week: int = Field(ge=0, le=6)
    period_id: str
    section_id: str
    subject_id: str
    faculty_id: str
    classroom_id: str


class TimetableEntryUpdate(BaseModel):
    faculty_id: str | None = None
    classroom_id: str | None = None
    is_cancelled: bool | None = None


class TimetableEntryRead(ORMBase):
    id: str
    college_id: str
    timetable_version_id: str
    day_of_week: int
    period_id: str
    section_id: str
    subject_id: str
    faculty_id: str
    classroom_id: str
    is_cancelled: bool
    period_label: str = ""
    section_code: str = ""
    subject_code: str = ""
    subject_name: str = ""
    faculty_name: str = ""
    classroom_label: str = ""


class TimetableSetupOptions(BaseModel):
    departments: list[dict]
    academic_years: list[dict]
    sections: list[dict]
    subjects: list[dict]
    classrooms: list[dict]
    faculty: list[dict]


class AttendanceRecordDetailRead(BaseModel):
    id: str
    student_id: str
    roll_number: str
    student_name: str
    ai_status: AttendancePredictionStatus
    ai_confidence: float | None
    ai_frames_matched: int
    faculty_status: FacultyDecisionStatus | None
    review_note: str | None


class AttendanceSessionSummaryRead(BaseModel):
    id: str
    college_id: str
    timetable_entry_id: str
    department_id: str
    section_id: str
    section_code: str
    subject_id: str
    subject_code: str
    subject_name: str
    assigned_faculty_id: str
    faculty_name: str
    classroom_label: str
    session_date: date
    status: AttendanceSessionStatus
    ai_generated_at: datetime | None
    approved_at: datetime | None
    ecap_posted_at: datetime | None
    total_students: int
    ai_present_count: int
    ai_absent_count: int
    needs_review_count: int


class AttendanceSessionDetailRead(BaseModel):
    session: AttendanceSessionSummaryRead
    records: list[AttendanceRecordDetailRead]


class StudentAttendanceHistoryItem(BaseModel):
    session_id: str
    session_date: date
    subject_code: str
    subject_name: str
    session_status: AttendanceSessionStatus
    ai_status: AttendancePredictionStatus
    faculty_status: FacultyDecisionStatus | None
    effective_status: str


class StudentAttendanceSummary(BaseModel):
    student_id: str
    roll_number: str
    total_sessions: int
    present_count: int
    absent_count: int
    pending_count: int
    attendance_percentage: float
    history: list[StudentAttendanceHistoryItem]
