from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.operations import AuditLog


def record_audit_log(
    db: Session,
    *,
    actor_user_id: str | None,
    college_id: str | None = None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    ip_address: str | None = None,
    before_state: dict | None = None,
    after_state: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        college_id=college_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        before_state=before_state,
        after_state=after_state,
        created_at=datetime.now(UTC),
    )
    db.add(entry)
    return entry
