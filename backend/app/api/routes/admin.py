import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.core.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User, UserRole
from app.schemas.auth import UserPublic
from app.services.audit import record_audit_event

router = APIRouter(prefix="/admin", tags=["admin"])


class RoleUpdateRequest(BaseModel):
    role: UserRole


class AuditLogEntry(BaseModel):
    id: uuid.UUID
    action: str
    detail: str | None
    actor_user_id: uuid.UUID | None

    model_config = {"from_attributes": True}


@router.get("/users", response_model=list[UserPublic])
async def list_org_users(
    current_user: User = Depends(require_role(UserRole.OWNER, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[User]:
    result = await db.execute(
        select(User).where(User.organization_id == current_user.organization_id)
    )
    return list(result.scalars().all())


@router.patch("/users/{user_id}/deactivate", response_model=UserPublic)
async def deactivate_user(
    user_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.OWNER, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> User:
    result = await db.execute(
        select(User).where(User.id == user_id, User.organization_id == current_user.organization_id)
    )
    target_user = result.scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")
    if target_user.id == current_user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate your own account.")

    target_user.is_active = False
    await record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="user.deactivated",
        detail=f"Deactivated user {target_user.email}",
    )
    await db.commit()
    await db.refresh(target_user)
    return target_user


@router.patch("/users/{user_id}/role", response_model=UserPublic)
async def update_user_role(
    user_id: uuid.UUID,
    payload: RoleUpdateRequest,
    current_user: User = Depends(require_role(UserRole.OWNER)),
    db: AsyncSession = Depends(get_db),
) -> User:
    result = await db.execute(
        select(User).where(User.id == user_id, User.organization_id == current_user.organization_id)
    )
    target_user = result.scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

    previous_role = target_user.role
    target_user.role = payload.role
    await record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="user.role_changed",
        detail=f"Changed {target_user.email} role from {previous_role.value} to {payload.role.value}",
    )
    await db.commit()
    await db.refresh(target_user)
    return target_user


@router.get("/audit-log", response_model=list[AuditLogEntry])
async def get_audit_log(
    current_user: User = Depends(require_role(UserRole.OWNER, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLog]:
    result = await db.execute(
        select(AuditLog)
        .where(AuditLog.organization_id == current_user.organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(200)
    )
    return list(result.scalars().all())
