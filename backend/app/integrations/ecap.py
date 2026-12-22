from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol


@dataclass(frozen=True)
class EcapAttendanceEntry:
    ecap_student_id: str
    roll_number: str
    status: str  # PRESENT | ABSENT | EXCUSED


@dataclass(frozen=True)
class EcapSubmissionPayload:
    idempotency_key: str
    session_id: str
    approval_id: str
    ecap_faculty_id: str
    ecap_subject_code: str
    ecap_batch_code: str
    session_date: str
    entries: list[EcapAttendanceEntry]


@dataclass(frozen=True)
class EcapSubmissionResult:
    accepted: bool
    simulated: bool
    external_reference_id: str | None
    confirmed_at: datetime | None
    message: str


class EcapAdapter(Protocol):
    """Official eCAP integration interface."""

    def submit_attendance(
        self,
        payload: EcapSubmissionPayload,
        *,
        simulate_failure: bool = False,
    ) -> EcapSubmissionResult:
        ...


class SimulatedEcapAdapter(EcapAdapter):
    """Clearly labeled simulated eCAP adapter until official college eCAP access is granted."""

    _idempotency_store: dict[str, EcapSubmissionResult] = {}

    def submit_attendance(
        self,
        payload: EcapSubmissionPayload,
        *,
        simulate_failure: bool = False,
    ) -> EcapSubmissionResult:
        if not payload.approval_id:
            raise ValueError(
                "Refused: cannot submit attendance to eCAP without faculty approval_id"
            )

        if payload.idempotency_key in self._idempotency_store:
            return self._idempotency_store[payload.idempotency_key]

        if simulate_failure:
            return EcapSubmissionResult(
                accepted=False,
                simulated=True,
                external_reference_id=None,
                confirmed_at=None,
                message="SIMULATED eCAP gateway timeout; safe to retry with same idempotency key.",
            )

        now = datetime.now(UTC)
        res = EcapSubmissionResult(
            accepted=True,
            simulated=True,
            external_reference_id=f"SIM-ECAP-{payload.session_id[:8].upper()}",
            confirmed_at=now,
            message="SIMULATED submission confirmed (official eCAP portal not connected).",
        )
        self._idempotency_store[payload.idempotency_key] = res
        return res
