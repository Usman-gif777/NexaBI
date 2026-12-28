import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import SharingServiceDep
from app.api.guard import CurrentUser
from app.schemas.auth import UserCandidate
from app.schemas.sharing import (
    AuditRead,
    LinkCreate,
    LinkCreated,
    LinkRead,
    LinkUpdate,
    SharesRead,
    ShareUserCreate,
    ShareUserRead,
    ShareUserUpdate,
)

router = APIRouter(prefix="/dashboards/{dashboard_id}/shares", tags=["sharing"])
NO_STORE = {"Cache-Control": "no-store"}


@router.get("", response_model=SharesRead)
def list_shares(dashboard_id: uuid.UUID, svc: SharingServiceDep) -> SharesRead:
    return svc.read(dashboard_id)


@router.get("/candidates", response_model=list[UserCandidate])
def find_people(dashboard_id: uuid.UUID, user: CurrentUser, svc: SharingServiceDep, q: Annotated[str, Query(min_length=3, max_length=80)]) -> list[UserCandidate]:
    """Owner-only (MANAGE): who can this dashboard be shared with? Replaces the old global user search."""
    return svc.candidates(dashboard_id, user.id, q)


@router.post("/users", response_model=ShareUserRead, status_code=201)
def share_with_user(dashboard_id: uuid.UUID, body: ShareUserCreate, user: CurrentUser, svc: SharingServiceDep) -> ShareUserRead:
    return svc.add_user(dashboard_id, user.id, body)


@router.put("/users/{share_user_id}", response_model=ShareUserRead)
def change_role(dashboard_id: uuid.UUID, share_user_id: uuid.UUID, body: ShareUserUpdate, user: CurrentUser, svc: SharingServiceDep) -> ShareUserRead:
    return svc.update_user(dashboard_id, user.id, share_user_id, body)


@router.delete("/users/{share_user_id}", status_code=204)
def revoke_user(dashboard_id: uuid.UUID, share_user_id: uuid.UUID, user: CurrentUser, svc: SharingServiceDep) -> Response:
    svc.remove_user(dashboard_id, user.id, share_user_id)
    return Response(status_code=204)


@router.post("/links", response_model=LinkCreated, status_code=201)
def create_link(dashboard_id: uuid.UUID, body: LinkCreate, response: Response, user: CurrentUser, svc: SharingServiceDep) -> LinkCreated:
    response.headers.update(NO_STORE)  # the only response that ever carries the raw token
    return svc.create_link(dashboard_id, user.id, body)


@router.patch("/links/{link_id}", response_model=LinkRead)
def update_link(dashboard_id: uuid.UUID, link_id: uuid.UUID, body: LinkUpdate, user: CurrentUser, svc: SharingServiceDep) -> LinkRead:
    return svc.update_link(dashboard_id, user.id, link_id, body)


@router.post("/links/{link_id}/regenerate", response_model=LinkCreated, status_code=201)
def regenerate_link(dashboard_id: uuid.UUID, link_id: uuid.UUID, response: Response, user: CurrentUser, svc: SharingServiceDep) -> LinkCreated:
    response.headers.update(NO_STORE)
    return svc.regenerate_link(dashboard_id, user.id, link_id)


@router.delete("/links/{link_id}", status_code=204)
def revoke_link(dashboard_id: uuid.UUID, link_id: uuid.UUID, user: CurrentUser, svc: SharingServiceDep) -> Response:
    svc.revoke_link(dashboard_id, user.id, link_id)
    return Response(status_code=204)


@router.get("/audit", response_model=list[AuditRead])
def audit_trail(dashboard_id: uuid.UUID, svc: SharingServiceDep) -> list[AuditRead]:
    return svc.audit_trail(dashboard_id)
