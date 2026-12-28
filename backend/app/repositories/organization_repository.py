import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.dashboard import Dashboard
from app.models.organization import Organization, OrganizationMember
from app.models.project import Project
from app.models.sharing import DashboardShare
from app.models.user import User


class OrganizationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, org_id: uuid.UUID) -> Organization | None:
        return self.db.get(Organization, org_id)

    def by_name(self, name: str) -> Organization | None:
        return self.db.scalar(select(Organization).where(func.lower(Organization.name) == name.lower()))

    def add(self, org: Organization) -> Organization:
        self.db.add(org)
        self.db.flush()
        return org

    def membership(self, org_id: uuid.UUID, user_id: uuid.UUID) -> OrganizationMember | None:
        return self.db.get(OrganizationMember, (org_id, user_id))

    def add_member(self, m: OrganizationMember) -> None:
        self.db.add(m)
        self.db.flush()

    def delete_member(self, m: OrganizationMember) -> None:
        self.db.delete(m)
        self.db.flush()

    def admin_count(self, org_id: uuid.UUID) -> int:
        return self.db.scalar(
            select(func.count()).select_from(OrganizationMember).where(
                OrganizationMember.organization_id == org_id, OrganizationMember.role == "admin"
            )
        ) or 0

    def members(self, org_id: uuid.UUID) -> list[tuple[OrganizationMember, User]]:
        rows = self.db.execute(
            select(OrganizationMember, User).join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == org_id).order_by(User.display_name)
        ).all()
        return [(m, u) for m, u in rows]

    def member_ids(self, org_id: uuid.UUID) -> set[uuid.UUID]:
        return set(self.db.scalars(select(OrganizationMember.user_id).where(OrganizationMember.organization_id == org_id)).all())

    def of_user(self, user_id: uuid.UUID) -> list[tuple[Organization, str]]:
        rows = self.db.execute(
            select(Organization, OrganizationMember.role).join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user_id).order_by(Organization.name)
        ).all()
        return [(o, r) for o, r in rows]

    def all_with_counts(self) -> list[tuple[Organization, int, int]]:
        out = []
        for o in self.db.scalars(select(Organization).order_by(Organization.name)).all():
            n = self.db.scalar(select(func.count()).select_from(OrganizationMember).where(OrganizationMember.organization_id == o.id)) or 0
            p = self.db.scalar(select(func.count()).select_from(Project).where(Project.organization_id == o.id)) or 0
            out.append((o, n, p))
        return out

    def org_of_dashboard(self, dashboard_id: uuid.UUID) -> uuid.UUID | None:
        return self.db.scalar(
            select(Project.organization_id).join(Dashboard, Dashboard.project_id == Project.id).where(Dashboard.id == dashboard_id)
        )

    def revoke_member_shares(self, org_id: uuid.UUID, user_id: uuid.UUID) -> int:
        """Delete the dashboard shares this person holds on dashboards of the organization's projects."""
        ids = select(Dashboard.id).join(Project, Project.id == Dashboard.project_id).where(Project.organization_id == org_id)
        res = self.db.execute(delete(DashboardShare).where(DashboardShare.user_id == user_id, DashboardShare.dashboard_id.in_(ids)))
        return res.rowcount or 0

    def get_project(self, project_id: uuid.UUID) -> Project | None:
        return self.db.get(Project, project_id)

    def revoke_shares_outside(self, project_id: uuid.UUID, keep: set[uuid.UUID]) -> int:
        """Delete shares on the project's dashboards held by anyone who is not in `keep`."""
        ids = select(Dashboard.id).where(Dashboard.project_id == project_id)
        stmt = delete(DashboardShare).where(DashboardShare.dashboard_id.in_(ids))
        if keep:
            stmt = stmt.where(DashboardShare.user_id.notin_(keep))
        return self.db.execute(stmt).rowcount or 0

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
