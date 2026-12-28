"""Organizations (company workspaces). Removing a member also removes their shares on the organization's dashboards.

* A system administrator creates organizations and may manage any of them.
* An organization administrator manages the members of THEIR organization.
* A project created inside an organization stays inside it: its dashboards can only be shared with members, so people of
  different organizations can never be given access to each other's work (public links are an explicit, separate choice).
Unknown organizations and organizations you do not belong to look the same (404). Standalone projects are unaffected.
"""

import uuid

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import ConflictError, NotFoundError
from app.models.organization import Organization, OrganizationMember
from app.models.user import User
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.organization import MemberRead, OrganizationRead
from app.services.auth_service import ForbiddenError, LastAdminError


class OrganizationService:
    def __init__(self, repo: OrganizationRepository, users: UserRepository) -> None:
        self.repo, self.users = repo, users

    # ------------------------------------------------------------------ helpers
    def _org(self, org_id: uuid.UUID) -> Organization:
        org = self.repo.get(org_id)
        if org is None:
            raise NotFoundError("Organization not found.")
        return org

    def _manage(self, actor: User, org_id: uuid.UUID) -> Organization:
        """Allowed: system administrators and administrators of this organization. Others: generic 404 / 403."""
        org = self._org(org_id)
        if actor.is_admin:
            return org
        m = self.repo.membership(org_id, actor.id)
        if m is None:
            raise NotFoundError("Organization not found.")
        if m.role != "admin":
            raise ForbiddenError("Only organization administrators can do this.")
        return org

    def require_member(self, user_id: uuid.UUID, org_id: uuid.UUID) -> None:
        """Used when creating a project inside an organization."""
        if self.repo.membership(org_id, user_id) is None:
            raise NotFoundError("Organization not found.")

    # ------------------------------------------------------------------ organizations
    def create(self, name: str, first_admin: uuid.UUID | None) -> OrganizationRead:
        name = name.strip()
        if not name:
            raise ConflictError("The name cannot be empty.")
        if self.repo.by_name(name) is not None:
            raise ConflictError("An organization with this name already exists.")
        admin = None
        if first_admin is not None:
            admin = self.users.get(first_admin)
            if admin is None or not admin.is_active:
                raise NotFoundError("That user was not found.")
        try:
            org = self.repo.add(Organization(name=name))
            if admin is not None:
                self.repo.add_member(OrganizationMember(organization_id=org.id, user_id=admin.id, role="admin"))
            self.repo.commit()
        except IntegrityError as exc:
            self.repo.rollback()
            raise ConflictError("An organization with this name already exists.") from exc
        return OrganizationRead(id=org.id, name=org.name, role=None, members=1 if admin else 0, projects=0)

    def list_all(self) -> list[OrganizationRead]:
        return [OrganizationRead(id=o.id, name=o.name, role=None, members=n, projects=p) for o, n, p in self.repo.all_with_counts()]

    def mine(self, user_id: uuid.UUID) -> list[OrganizationRead]:
        return [OrganizationRead(id=o.id, name=o.name, role=r, members=None, projects=None) for o, r in self.repo.of_user(user_id)]

    # ------------------------------------------------------------------ moving a project
    def move_project(self, actor: User, project_id: uuid.UUID, org_id: uuid.UUID | None) -> int:
        """Owner only (the route guard). Moving INTO an organization needs membership of it; shares held by people outside
        it are removed so the "organization dashboards are shared only inside the organization" rule keeps holding.
        Returns how many shares were removed. Moving to personal (None) keeps every share."""
        project = self.repo.get_project(project_id)
        if project is None:
            raise NotFoundError("Project not found.")
        removed = 0
        if org_id is not None:
            self.require_member(actor.id, org_id)
            removed = self.repo.revoke_shares_outside(project_id, self.repo.member_ids(org_id))
        project.organization_id = org_id
        self.repo.commit()
        return removed

    # ------------------------------------------------------------------ members
    def members(self, actor: User, org_id: uuid.UUID) -> list[MemberRead]:
        self._manage(actor, org_id)
        return [MemberRead(user_id=u.id, display_name=u.display_name, email=u.email, role=m.role) for m, u in self.repo.members(org_id)]

    def add_member(self, actor: User, org_id: uuid.UUID, user_id: uuid.UUID, role: str) -> MemberRead:
        self._manage(actor, org_id)
        target = self.users.get(user_id)
        if target is None or not target.is_active:
            raise NotFoundError("That user was not found.")
        if self.repo.membership(org_id, user_id) is not None:
            raise ConflictError("That person is already a member. Change their role instead.")
        self.repo.add_member(OrganizationMember(organization_id=org_id, user_id=user_id, role=role))
        self.repo.commit()
        return MemberRead(user_id=target.id, display_name=target.display_name, email=target.email, role=role)

    def set_role(self, actor: User, org_id: uuid.UUID, user_id: uuid.UUID, role: str) -> None:
        self._manage(actor, org_id)
        m = self.repo.membership(org_id, user_id)
        if m is None:
            raise NotFoundError("That person is not a member.")
        if m.role == "admin" and role != "admin" and self.repo.admin_count(org_id) <= 1:
            raise LastAdminError("An organization must keep at least one administrator.")
        m.role = role
        self.repo.commit()

    def remove_member(self, actor: User, org_id: uuid.UUID, user_id: uuid.UUID) -> None:
        self._manage(actor, org_id)
        m = self.repo.membership(org_id, user_id)
        if m is None:
            raise NotFoundError("That person is not a member.")
        if m.role == "admin" and self.repo.admin_count(org_id) <= 1:
            raise LastAdminError("An organization must keep at least one administrator.")
        self.repo.delete_member(m)
        self.repo.revoke_member_shares(org_id, user_id)  # they must not keep access to the organization's dashboards
        self.repo.commit()
