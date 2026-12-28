"""Administrator-only area: accounts, audit trail, system overview. Every route has an ADMIN rule in `api/guard.py`."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import DbSession
from app.api.guard import AuthServiceDep, CurrentUser
from app.core.config import Settings, get_settings
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AdminCreateUser,
    AdminPasswordReset,
    AdminUserRead,
    AdminUserUpdate,
    UserRead,
)
from app.services import audit_log, system_service
from app.storage.base import StorageService
from app.storage.deps import get_storage

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[AdminUserRead])
def list_users(db: DbSession) -> list[AdminUserRead]:
    return [AdminUserRead.model_validate(u) for u in UserRepository(db).all_users()]


@router.post("/users", response_model=UserRead, status_code=201)
def create_user(body: AdminCreateUser, auth: AuthServiceDep) -> UserRead:
    """Create an account for a colleague (also works while self-registration is closed)."""
    return UserRead.model_validate(auth.create_user(body))


@router.patch("/users/{user_id}", response_model=AdminUserRead)
def update_user(user_id: uuid.UUID, body: AdminUserUpdate, auth: AuthServiceDep, actor: CurrentUser) -> AdminUserRead:
    """Activate/deactivate an account or grant/revoke administrator rights (the last administrator is protected)."""
    return AdminUserRead.model_validate(auth.admin_update_user(actor, user_id, body))


@router.post("/users/{user_id}/reset-mfa", status_code=204)
def reset_mfa(user_id: uuid.UUID, auth: AuthServiceDep) -> None:
    """Switch two-factor off for someone who lost their device and recovery codes. Signs them out everywhere."""
    auth.admin_reset_mfa(user_id)


@router.post("/users/{user_id}/reset-password", status_code=204)
def reset_password(user_id: uuid.UUID, body: AdminPasswordReset, auth: AuthServiceDep) -> None:
    """Administrator-assisted reset (there is no e-mail delivery). Signs the person out everywhere."""
    auth.admin_reset_password(user_id, body)


class AuditRow(BaseModel):
    id: uuid.UUID
    created_at: datetime
    actor_id: uuid.UUID | None
    actor_name: str | None
    action: str
    target_kind: str | None
    target_id: str | None
    outcome: str
    status_code: int | None


@router.get("/audit", response_model=list[AuditRow])
def audit(
    db: DbSession,
    action: Annotated[str | None, Query(max_length=60)] = None,
    actor_id: uuid.UUID | None = None,
    outcome: Annotated[str | None, Query(pattern="^(success|denied|failed)$")] = None,
    before: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditRow]:
    rows = audit_log.query(db, action=action, actor_id=actor_id, outcome=outcome, before=before, limit=limit)
    names = {u.id: u.display_name for u in UserRepository(db).all_users()}
    return [
        AuditRow(id=r.id, created_at=r.created_at, actor_id=r.actor_id, actor_name=names.get(r.actor_id),
                 action=r.action, target_kind=r.target_kind, target_id=r.target_id, outcome=r.outcome,
                 status_code=r.status_code)
        for r in rows
    ]


@router.get("/system")
def system(db: DbSession, settings: Annotated[Settings, Depends(get_settings)],
           storage: Annotated[StorageService, Depends(get_storage)]) -> dict:
    return system_service.overview(db, settings, storage)
