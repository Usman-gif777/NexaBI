"""Who may touch what. One place decides, so every route is covered the same way.

Roles on a dashboard: owner (owns its project) > editor > viewer (via a share). A route declares the minimum role it
needs on the dashboard it names and whether data references in its request (project/worksheet/KPI ids) may be satisfied by
a share instead of ownership. Anything the user cannot reach is reported as "not found", never "forbidden", so the
existence of someone else's project or dashboard is not revealed. A role that is too low on something the user CAN see
is a 403 with a plain explanation.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from app.core.exceptions import NotFoundError
from app.repositories.access_repository import AccessRepository, Resolved
from app.services.auth_service import ForbiddenError

Role = Literal["owner", "editor", "viewer"]
_RANK = {"viewer": 1, "editor": 2, "owner": 3}
NOT_FOUND = "The requested resource was not found."
# Kinds that never resolve to "missing => 404" because a stale reference (a deleted KPI) is a normal, recoverable state.
LENIENT_KINDS = {"kpi", "measure"}


@dataclass(frozen=True)
class Rule:
    dash: Role | None  # minimum role on a dashboard named by the request; None = no dashboard needed
    via_share: bool  # may data references be satisfied by a share?
    auth_only: bool = False
    admin: bool = False  # only administrators


AUTH = Rule(None, False, True)
ADMIN = Rule(None, False, True, admin=True)
OWNER = Rule("owner", False)
MANAGE = Rule("owner", False)
VIEW = Rule("viewer", True)
EDIT = Rule("editor", True)

Ref = tuple[str, uuid.UUID]


class AccessService:
    def __init__(self, repo: AccessRepository) -> None:
        self.repo = repo

    # --- roles
    def dashboard_role(self, user_id: uuid.UUID, dashboard_id: uuid.UUID) -> Role | None:
        project = self.repo.resolve("dashboard", dashboard_id)
        if project is None:
            return None
        if self.repo.project_owner(project.project_id) == user_id:
            return "owner"
        share = self.repo.share_role(user_id, dashboard_id)
        return share if share in ("editor", "viewer") else None  # type: ignore[return-value]

    def owns_project(self, user_id: uuid.UUID, project_id: uuid.UUID) -> bool:
        return self.repo.project_owner(project_id) == user_id

    def require_dashboard(self, user_id: uuid.UUID, dashboard_id: uuid.UUID, minimum: Role) -> Role:
        role = self.dashboard_role(user_id, dashboard_id)
        if role is None:
            raise NotFoundError(NOT_FOUND)
        if _RANK[role] < _RANK[minimum]:
            raise ForbiddenError(_why(role, minimum))
        return role

    def visible_project_ids(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        return list(self.repo.owned_project_ids(user_id))

    # --- request authorisation
    def authorize(self, user_id: uuid.UUID, rule: Rule, refs: list[Ref]) -> None:
        if rule.auth_only and not refs:
            return
        shared_ws: set[uuid.UUID] | None = None
        shared_projects: set[uuid.UUID] | None = None
        dash_role: Role | None = None
        for kind, rid in refs:
            where: Resolved | None = self.repo.resolve(kind, rid)
            if where is None:
                if kind in LENIENT_KINDS:
                    continue
                raise NotFoundError(NOT_FOUND)
            owner = self.repo.project_owner(where.project_id) == user_id
            if where.dashboard_id is not None and kind in ("dashboard", "page", "widget", "filter", "export", "conversation"):
                role = self.dashboard_role(user_id, where.dashboard_id)
                if role is None:
                    raise NotFoundError(NOT_FOUND)
                if kind == "conversation" and not owner:
                    raise NotFoundError(NOT_FOUND)  # AI conversations belong to the project owner
                need = rule.dash or "owner"
                if _RANK[role] < _RANK[need]:
                    raise ForbiddenError(_why(role, need))
                dash_role = role
                continue
            if owner:
                continue
            if not rule.via_share or kind in ("data_source", "conversation"):
                raise NotFoundError(NOT_FOUND)
            if kind == "project":
                shared_projects = shared_projects if shared_projects is not None else self.repo.shared_project_ids(user_id)
                if where.project_id not in shared_projects:
                    raise NotFoundError(NOT_FOUND)
            else:  # worksheet, kpi, measure
                shared_ws = shared_ws if shared_ws is not None else self.repo.shared_worksheet_ids(user_id)
                if where.worksheet_id not in shared_ws:
                    raise NotFoundError(NOT_FOUND)
        if rule.dash is not None and dash_role is None and rule.dash != "owner" and not refs:
            raise NotFoundError(NOT_FOUND)


def _why(role: Role, need: Role) -> str:
    if need == "owner":
        return "Only the owner can do this."
    if role == "viewer":
        return "You have view-only access to this dashboard."
    return "You do not have permission to do this."
