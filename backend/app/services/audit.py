import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)


async def record_audit_event(
    db: AsyncSession,
    organization_id: uuid.UUID,
    action: str,
    actor_user_id: uuid.UUID | None = None,
    detail: str | None = None,
    metadata: dict | None = None,
) -> None:
    """Writes an audit log row on the caller's existing session/transaction.
    Does not commit -- the caller's own commit persists it alongside the
    action being audited, so an audit entry never exists for an action that
    didn't actually happen (or vice versa)."""
    try:
        entry = AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            detail=detail,
            metadata_json=metadata,
        )
        db.add(entry)
    except Exception:  # noqa: BLE001 - audit logging must never break the caller
        logger.exception("Failed to record audit event '%s' (non-fatal)", action)
