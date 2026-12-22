from enum import StrEnum


class CameraManufacturer(StrEnum):
    HIKVISION = "hikvision"
    DAHUA = "dahua"
    UNIVIEW = "uniview"
    GENERIC_ONVIF = "generic_onvif"
    ANALOG_DVR = "analog_dvr"
    SIMULATED = "simulated"


class StreamProtocol(StrEnum):
    RTSP = "rtsp"
    ONVIF_RTSP = "onvif_rtsp"
    HTTP_SNAPSHOT = "http_snapshot"
    SIMULATED = "simulated"


class DeviceStatus(StrEnum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    DEGRADED = "DEGRADED"
    MAINTENANCE = "MAINTENANCE"
    UNCONFIGURED = "UNCONFIGURED"


class NetworkDeviceType(StrEnum):
    ROUTER = "router"
    CORE_SWITCH = "core_switch"
    ACCESS_SWITCH = "access_switch"
    NVR_DVR = "nvr_dvr"
    APP_SERVER = "app_server"
    AI_WORKER = "ai_worker"
    CAMERA = "camera"


class AttendanceSessionStatus(StrEnum):
    GENERATED = "GENERATED"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    FACULTY_REVIEW = "FACULTY_REVIEW"
    DRAFT_SAVED = "DRAFT_SAVED"
    APPROVED_BY_FACULTY = "APPROVED_BY_FACULTY"
    READY_FOR_ECAP = "READY_FOR_ECAP"
    SUBMISSION_IN_PROGRESS = "SUBMISSION_IN_PROGRESS"
    POSTED_SUCCESSFULLY = "POSTED_SUCCESSFULLY"
    REJECTED = "REJECTED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    SUBMISSION_FAILED = "SUBMISSION_FAILED"
    CORRECTION_REQUESTED = "CORRECTION_REQUESTED"
    CANCELLED = "CANCELLED"


class AttendancePredictionStatus(StrEnum):
    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    UNCERTAIN = "UNCERTAIN"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class FacultyDecisionStatus(StrEnum):
    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    EXCUSED = "EXCUSED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class EcapSubmissionStatus(StrEnum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class CorrectionRequestStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class BiometricConsentStatus(StrEnum):
    PENDING = "PENDING"
    GRANTED = "GRANTED"
    REVOKED = "REVOKED"
    ALTERNATIVE_VERIFICATION = "ALTERNATIVE_VERIFICATION"


class ImportCategory(StrEnum):
    DEPARTMENTS = "departments"
    FACULTY = "faculty"
    STUDENTS = "students"
    CLASSROOMS = "classrooms"
    SUBJECTS = "subjects"
    TIMETABLE = "timetable"
    CAMERAS = "cameras"
    NVR_DVRS = "nvr_dvrs"


class ImportJobStatus(StrEnum):
    UPLOADED = "UPLOADED"
    PARSED = "PARSED"
    MAPPED = "MAPPED"
    VALIDATED = "VALIDATED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"


class DuplicateStrategy(StrEnum):
    SKIP = "skip"
    UPDATE = "update"
    REJECT = "reject"


class ImportErrorCode(StrEnum):
    VALIDATION = "VALIDATION"
    DUPLICATE = "DUPLICATE"
    MISSING_FK = "MISSING_FK"
    TIMETABLE_CONFLICT = "TIMETABLE_CONFLICT"
    SECURITY = "SECURITY"

