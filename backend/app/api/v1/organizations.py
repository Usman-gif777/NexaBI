"""Organizations. Authorization beyond "signed in" is decided in `OrganizationService` (system admin / organization admin)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import DbSession
from app.api.guard import CurrentUser
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.organization import (
    MemberAdd,
    MemberRead,
    MemberRoleUpdate,
    OrganizationCreate,
    OrganizationRead,
    ProjectMove,
    ProjectMoved,
)
from app.services.organization_service import OrganizationService


def get_org_service(db: DbSession) -> OrganizationService:
    return OrganizationService(OrganizationRepository(db), UserRepository(db))


OrgService = Annotated[OrganizationService, Depends(get_org_service)]
router = APIRouter(tags=["organizations"])


@router.get("/organizations", response_model=list[OrganizationRead])
def my_organizations(user: CurrentUser, svc: OrgService) -> list[OrganizationRead]:
    return svc.mine(user.id)


@router.get("/admin/organizations", response_model=list[OrganizationRead])
def all_organizations(svc: OrgService) -> list[OrganizationRead]:
    return svc.list_all()


@router.post("/admin/organizations", response_model=OrganizationRead, status_code=201)
def create_organization(body: OrganizationCreate, svc: OrgService) -> OrganizationRead:
    return svc.create(body.name, body.first_admin_user_id)


@router.get("/organizations/{org_id}/members", response_model=list[MemberRead])
def members(org_id: uuid.UUID, user: CurrentUser, svc: OrgService) -> list[MemberRead]:
    return svc.members(user, org_id)


@router.post("/organizations/{org_id}/members", response_model=MemberRead, status_code=201)
def add_member(org_id: uuid.UUID, body: MemberAdd, user: CurrentUser, svc: OrgService) -> MemberRead:
    return svc.add_member(user, org_id, body.user_id, body.role)


@router.put("/organizations/{org_id}/members/{member_id}", status_code=204)
def set_role(org_id: uuid.UUID, member_id: uuid.UUID, body: MemberRoleUpdate, user: CurrentUser, svc: OrgService) -> None:
    svc.set_role(user, org_id, member_id, body.role)


@router.delete("/organizations/{org_id}/members/{member_id}", status_code=204)
def remove_member(org_id: uuid.UUID, member_id: uuid.UUID, user: CurrentUser, svc: OrgService) -> None:
    svc.remove_member(user, org_id, member_id)


@router.put("/projects/{project_id}/organization", response_model=ProjectMoved)
def move_project(project_id: uuid.UUID, body: ProjectMove, user: CurrentUser, svc: OrgService) -> ProjectMoved:
    """Move your own project into an organization you belong to (or back to personal)."""
    removed = svc.move_project(user, project_id, body.organization_id)
    return ProjectMoved(organization_id=body.organization_id, shares_removed=removed)
