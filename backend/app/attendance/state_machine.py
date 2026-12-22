from app.models.enums import AttendanceSessionStatus

ALLOWED_TRANSITIONS: dict[AttendanceSessionStatus, set[AttendanceSessionStatus]] = {
    AttendanceSessionStatus.GENERATED: {
        AttendanceSessionStatus.PENDING_VERIFICATION,
        AttendanceSessionStatus.NEEDS_REVIEW,
        AttendanceSessionStatus.CANCELLED,
    },
    AttendanceSessionStatus.NEEDS_REVIEW: {
        AttendanceSessionStatus.PENDING_VERIFICATION,
        AttendanceSessionStatus.FACULTY_REVIEW,
        AttendanceSessionStatus.DRAFT_SAVED,
        AttendanceSessionStatus.APPROVED_BY_FACULTY,
        AttendanceSessionStatus.REJECTED,
        AttendanceSessionStatus.CANCELLED,
    },
    AttendanceSessionStatus.PENDING_VERIFICATION: {
        AttendanceSessionStatus.FACULTY_REVIEW,
        AttendanceSessionStatus.DRAFT_SAVED,
        AttendanceSessionStatus.APPROVED_BY_FACULTY,
        AttendanceSessionStatus.REJECTED,
        AttendanceSessionStatus.CANCELLED,
    },
    AttendanceSessionStatus.FACULTY_REVIEW: {
        AttendanceSessionStatus.DRAFT_SAVED,
        AttendanceSessionStatus.APPROVED_BY_FACULTY,
        AttendanceSessionStatus.REJECTED,
        AttendanceSessionStatus.NEEDS_REVIEW,
    },
    AttendanceSessionStatus.DRAFT_SAVED: {
        AttendanceSessionStatus.FACULTY_REVIEW,
        AttendanceSessionStatus.DRAFT_SAVED,
        AttendanceSessionStatus.APPROVED_BY_FACULTY,
        AttendanceSessionStatus.REJECTED,
    },
    AttendanceSessionStatus.APPROVED_BY_FACULTY: {
        AttendanceSessionStatus.READY_FOR_ECAP,
    },
    AttendanceSessionStatus.READY_FOR_ECAP: {
        AttendanceSessionStatus.SUBMISSION_IN_PROGRESS,
    },
    AttendanceSessionStatus.SUBMISSION_IN_PROGRESS: {
        AttendanceSessionStatus.POSTED_SUCCESSFULLY,
        AttendanceSessionStatus.SUBMISSION_FAILED,
    },
    AttendanceSessionStatus.SUBMISSION_FAILED: {
        AttendanceSessionStatus.READY_FOR_ECAP,
        AttendanceSessionStatus.SUBMISSION_IN_PROGRESS,
    },
    AttendanceSessionStatus.POSTED_SUCCESSFULLY: {
        AttendanceSessionStatus.CORRECTION_REQUESTED,
    },
    AttendanceSessionStatus.CORRECTION_REQUESTED: {
        AttendanceSessionStatus.POSTED_SUCCESSFULLY,
        AttendanceSessionStatus.READY_FOR_ECAP,
    },
    AttendanceSessionStatus.REJECTED: {
        AttendanceSessionStatus.PENDING_VERIFICATION,
        AttendanceSessionStatus.CANCELLED,
    },
    AttendanceSessionStatus.CANCELLED: set(),
}


class InvalidStateTransitionError(ValueError):
    """Raised when an action violates the attendance governance state machine."""


def validate_transition(
    current: AttendanceSessionStatus,
    target: AttendanceSessionStatus,
    *,
    actor_is_ai: bool = False,
) -> None:
    if actor_is_ai and target in {
        AttendanceSessionStatus.APPROVED_BY_FACULTY,
        AttendanceSessionStatus.READY_FOR_ECAP,
        AttendanceSessionStatus.SUBMISSION_IN_PROGRESS,
        AttendanceSessionStatus.POSTED_SUCCESSFULLY,
    }:
        raise InvalidStateTransitionError(
            "Governance rule violation: AI cannot approve or submit attendance to eCAP."
        )

    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Invalid transition from {current.value} to {target.value}"
        )
