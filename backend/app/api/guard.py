"""The single gate in front of every authenticated route.

1. Authenticates the session cookie (401 otherwise) and rejects cross-site state changes (CSRF).
2. Looks up the route's rule in RULES. A route with no rule is DENIED (403) - a new endpoint cannot be forgotten; the test
   suite also fails until it is classified.
3. Collects every resource id the request names (path, query, JSON body) and asks AccessService whether this user may
   reach each of them at the level the rule demands.
"""

import json
import uuid
from typing import Annotated

from fastapi import Depends, Request

from app.api.deps import DbSession
from app.core.config import Settings, get_settings
from app.models.user import User
from app.repositories.access_repository import AccessRepository
from app.repositories.user_repository import UserRepository
from app.services.access_service import (
    ADMIN,
    AUTH,
    EDIT,
    MANAGE,
    OWNER,
    VIEW,
    AccessService,
    Ref,
    Rule,
)
from app.services.auth_service import AuthError, AuthService, ForbiddenError

PATH_KINDS = {
    "project_id": "project", "data_source_id": "data_source", "worksheet_id": "worksheet", "measure_id": "measure",
    "kpi_id": "kpi", "dashboard_id": "dashboard", "page_id": "page", "widget_id": "widget", "filter_id": "filter",
    "export_id": "export", "conversation_id": "conversation",
}
BODY_KINDS = {
    "project_id": "project", "data_source_id": "data_source", "worksheet_id": "worksheet", "worksheet_ids": "worksheet",
    "source_worksheet_id": "worksheet", "dashboard_id": "dashboard", "conversation_id": "conversation",
    "kpi_id": "kpi", "kpi_ids": "kpi", "measure_id": "measure",
}
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

# (METHOD, route template without the /api/v1 prefix) -> rule. Every authenticated route must be listed.
RULES: dict[tuple[str, str], Rule] = {
    # projects / data sources / worksheets: the owner only
    ("GET", "/projects"): AUTH, ("POST", "/projects"): AUTH,
    ("GET", "/projects/{project_id}"): OWNER, ("PUT", "/projects/{project_id}"): OWNER, ("DELETE", "/projects/{project_id}"): OWNER,
    ("POST", "/projects/{project_id}/data-sources"): OWNER,
    ("GET", "/data-sources"): AUTH,
    ("GET", "/data-sources/{data_source_id}"): OWNER, ("DELETE", "/data-sources/{data_source_id}"): OWNER,
    ("GET", "/data-sources/{data_source_id}/download"): OWNER, ("POST", "/data-sources/{data_source_id}/process"): OWNER,
    ("GET", "/data-sources/{data_source_id}/worksheets"): OWNER,
    ("GET", "/worksheets/{worksheet_id}"): OWNER, ("PATCH", "/worksheets/{worksheet_id}/selection"): OWNER,
    ("GET", "/worksheets/{worksheet_id}/preview"): OWNER, ("GET", "/worksheets/{worksheet_id}/header-detection"): OWNER,
    ("PATCH", "/worksheets/{worksheet_id}/header"): OWNER, ("GET", "/worksheets/{worksheet_id}/profile"): OWNER,
    ("GET", "/worksheets/{worksheet_id}/columns"): OWNER, ("GET", "/worksheets/{worksheet_id}/columns/{column_id}/profile"): OWNER,
    ("POST", "/worksheets/{worksheet_id}/reprocess"): OWNER,
    # calculations: reading definitions of a worksheet a dashboard uses is allowed through a share; changing them is not
    ("GET", "/worksheets/{worksheet_id}/fields"): VIEW, ("PATCH", "/worksheets/{worksheet_id}/fields/{column_id}/role"): OWNER,
    ("GET", "/worksheets/{worksheet_id}/measures"): VIEW, ("POST", "/worksheets/{worksheet_id}/measures"): OWNER,
    ("POST", "/worksheets/{worksheet_id}/measures/validate"): OWNER, ("POST", "/worksheets/{worksheet_id}/measures/preview"): OWNER,
    ("GET", "/measures/{measure_id}"): VIEW, ("PUT", "/measures/{measure_id}"): OWNER, ("DELETE", "/measures/{measure_id}"): OWNER,
    ("POST", "/measures/{measure_id}/preview"): OWNER,
    ("POST", "/worksheets/{worksheet_id}/aggregate"): OWNER, ("POST", "/worksheets/{worksheet_id}/date-groups"): OWNER,
    ("POST", "/worksheets/{worksheet_id}/period-comparison"): OWNER,
    ("GET", "/kpi-templates"): AUTH,
    ("GET", "/worksheets/{worksheet_id}/kpis"): VIEW, ("POST", "/worksheets/{worksheet_id}/kpis"): OWNER,
    ("POST", "/worksheets/{worksheet_id}/kpis/preview"): OWNER,
    ("GET", "/kpis/{kpi_id}"): VIEW, ("PUT", "/kpis/{kpi_id}"): OWNER, ("DELETE", "/kpis/{kpi_id}"): OWNER,
    ("POST", "/kpis/{kpi_id}/calculate"): OWNER,
    # dashboards
    ("GET", "/dashboard-templates"): AUTH,
    ("POST", "/dashboard-templates/{template_id}/preview"): OWNER,
    ("POST", "/dashboard-templates/{template_id}/apply"): OWNER,
    ("POST", "/dashboards/recommendations"): OWNER, ("POST", "/dashboards/plan"): OWNER,
    ("POST", "/dashboards/widget-preview"): OWNER, ("POST", "/dashboards/generate"): OWNER,
    ("POST", "/dashboards/evaluate"): VIEW, ("POST", "/dashboards/filter-options"): VIEW,
    ("GET", "/dashboards"): AUTH, ("POST", "/dashboards"): OWNER,
    ("GET", "/dashboards/{dashboard_id}"): VIEW, ("GET", "/dashboards/{dashboard_id}/access"): VIEW, ("PUT", "/dashboards/{dashboard_id}"): MANAGE,
    ("DELETE", "/dashboards/{dashboard_id}"): MANAGE,
    ("GET", "/dashboards/{dashboard_id}/configuration"): VIEW, ("POST", "/dashboards/{dashboard_id}/results"): VIEW,
    ("POST", "/dashboards/{dashboard_id}/refresh"): EDIT, ("GET", "/dashboards/{dashboard_id}/pages"): VIEW,
    ("POST", "/dashboards/{dashboard_id}/pages"): EDIT, ("PUT", "/dashboards/{dashboard_id}/pages/order"): EDIT,
    ("PUT", "/dashboard-pages/{page_id}"): EDIT, ("DELETE", "/dashboard-pages/{page_id}"): EDIT,
    ("GET", "/dashboard-pages/{page_id}/widgets"): VIEW, ("POST", "/dashboard-pages/{page_id}/widgets"): EDIT,
    ("PUT", "/dashboard-pages/{page_id}/layout"): EDIT,
    ("GET", "/dashboard-widgets/{widget_id}"): VIEW, ("PUT", "/dashboard-widgets/{widget_id}"): EDIT,
    ("DELETE", "/dashboard-widgets/{widget_id}"): EDIT, ("POST", "/dashboard-widgets/{widget_id}/results"): VIEW,
    ("POST", "/dashboard-widgets/{widget_id}/refresh"): EDIT, ("GET", "/dashboard-widgets/{widget_id}/trace"): VIEW,
    ("PUT", "/dashboards/{dashboard_id}/document"): EDIT, ("POST", "/dashboards/{dashboard_id}/validate"): VIEW,
    ("POST", "/dashboards/{dashboard_id}/publish"): MANAGE, ("POST", "/dashboards/{dashboard_id}/unpublish"): MANAGE,
    ("GET", "/dashboards/{dashboard_id}/filters"): VIEW, ("POST", "/dashboards/{dashboard_id}/filters"): EDIT,
    ("PUT", "/dashboard-filters/{filter_id}"): EDIT, ("DELETE", "/dashboard-filters/{filter_id}"): EDIT,
    # exports: anyone who can view a dashboard can export what they can see
    ("POST", "/dashboards/{dashboard_id}/export"): VIEW, ("GET", "/exports/{export_id}"): VIEW,
    ("GET", "/exports/{export_id}/download"): VIEW,
    # organizations: membership/role checks live in OrganizationService (generic 404 / 403)
    ("PUT", "/projects/{project_id}/organization"): OWNER,
    ("GET", "/organizations"): AUTH, ("GET", "/admin/organizations"): ADMIN, ("POST", "/admin/organizations"): ADMIN,
    ("POST", "/admin/users/{user_id}/reset-mfa"): ADMIN,
    ("GET", "/organizations/{org_id}/members"): AUTH, ("POST", "/organizations/{org_id}/members"): AUTH,
    ("PUT", "/organizations/{org_id}/members/{member_id}"): AUTH, ("DELETE", "/organizations/{org_id}/members/{member_id}"): AUTH,
    # sharing management: owner only
    ("GET", "/dashboards/{dashboard_id}/shares"): MANAGE,
    ("POST", "/dashboards/{dashboard_id}/shares/users"): MANAGE,
    ("PUT", "/dashboards/{dashboard_id}/shares/users/{share_user_id}"): MANAGE,
    ("DELETE", "/dashboards/{dashboard_id}/shares/users/{share_user_id}"): MANAGE,
    ("POST", "/dashboards/{dashboard_id}/shares/links"): MANAGE,
    ("PATCH", "/dashboards/{dashboard_id}/shares/links/{link_id}"): MANAGE,
    ("POST", "/dashboards/{dashboard_id}/shares/links/{link_id}/regenerate"): MANAGE,
    ("DELETE", "/dashboards/{dashboard_id}/shares/links/{link_id}"): MANAGE,
    ("GET", "/dashboards/{dashboard_id}/shares/audit"): MANAGE,
    ("GET", "/dashboards/{dashboard_id}/shares/candidates"): MANAGE,
    # administration: account creation
    ("GET", "/admin/users"): ADMIN, ("POST", "/admin/users"): ADMIN,
    ("PATCH", "/admin/users/{user_id}"): ADMIN, ("POST", "/admin/users/{user_id}/reset-password"): ADMIN,
    ("GET", "/admin/audit"): ADMIN, ("GET", "/admin/system"): ADMIN,
    # AI: global configuration and the connection test are administrators'; everyone may ask whether AI is available and
    # see their OWN usage (administrators see all of it); project-level features are the owner's; editing needs edit rights
    ("GET", "/ai/availability"): AUTH,
    ("GET", "/ai/status"): ADMIN, ("POST", "/ai/test-connection"): ADMIN, ("GET", "/ai/usage"): AUTH,
    ("GET", "/ai/usage/history"): AUTH,
    ("POST", "/ai/chat"): OWNER, ("POST", "/ai/insights"): OWNER, ("POST", "/ai/dashboard/edit"): EDIT,
    ("POST", "/ai/dashboard/generate"): OWNER, ("POST", "/ai/dashboard/validate"): OWNER,
    ("POST", "/ai/dashboard/apply"): OWNER,
    ("GET", "/ai/conversations"): AUTH, ("GET", "/ai/conversations/{conversation_id}"): OWNER,
    ("DELETE", "/ai/conversations/{conversation_id}"): OWNER,
}
PREFIX = "/api/v1"


def _walk(node: object, out: list[Ref], depth: int = 0, budget: list[int] | None = None) -> None:
    budget = budget if budget is not None else [5000]
    if depth > 14 or budget[0] <= 0:
        return
    budget[0] -= 1
    if isinstance(node, dict):
        for k, v in node.items():
            kind = BODY_KINDS.get(k)
            if kind is not None:
                vals = v if isinstance(v, list) else [v]
                for x in vals:
                    if isinstance(x, str):
                        try:
                            out.append((kind, uuid.UUID(x)))
                        except ValueError:
                            continue
            if isinstance(v, (dict, list)):
                _walk(v, out, depth + 1, budget)
    elif isinstance(node, list):
        for x in node:
            _walk(x, out, depth + 1, budget)


def _client_ip(request: Request) -> str:
    """The caller's address for rate limiting. X-Forwarded-For is believed ONLY for the number of proxies the operator
    declared (TRUSTED_PROXY_HOPS); otherwise anyone could pick their own address by sending the header."""
    hops = get_settings().trusted_proxy_hops
    if hops > 0:
        parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return request.client.host if request.client else "unknown"


def _origin_ok(request: Request, settings: Settings) -> bool:
    origin = request.headers.get("origin")
    if origin is None:
        return True  # non-browser client; browsers always send Origin on cross-site writes
    host = request.headers.get("host", "")
    return origin in settings.cors_origins or origin.split("://", 1)[-1] == host


def get_auth_service(db: DbSession, settings: Annotated[Settings, Depends(get_settings)]) -> AuthService:
    return AuthService(UserRepository(db), settings)


def get_access_service(db: DbSession) -> AccessService:
    return AccessService(AccessRepository(db))


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
AccessServiceDep = Annotated[AccessService, Depends(get_access_service)]


def current_user(request: Request, auth: AuthServiceDep, settings: Annotated[Settings, Depends(get_settings)]) -> User:
    found = auth.user_for_token(request.cookies.get(settings.session_cookie_name))
    if found is None:
        raise AuthError("Sign in to continue.")
    if request.method in UNSAFE and not _origin_ok(request, settings):
        raise ForbiddenError("This request came from an untrusted origin.")
    return found[0]


CurrentUser = Annotated[User, Depends(current_user)]


async def authorize(request: Request, user: CurrentUser, access: AccessServiceDep) -> User:
    route = request.scope.get("route")
    template = getattr(route, "path", "")
    key = (request.method, template.removeprefix(PREFIX))
    rule = RULES.get(key)
    if rule is None:
        raise ForbiddenError("This action is not available.")
    refs: list[Ref] = []
    for name, value in request.path_params.items():
        kind = PATH_KINDS.get(name)
        if kind is not None:
            try:
                refs.append((kind, uuid.UUID(str(value))))
            except ValueError:
                continue
    if request.method in {"POST", "PUT", "PATCH"} and "json" in request.headers.get("content-type", ""):
        try:
            _walk(json.loads(await request.body() or b"null"), refs)
        except ValueError:
            pass  # malformed JSON: FastAPI answers 422
    if rule.admin and not user.is_admin:
        raise ForbiddenError("This action is limited to administrators.")
    access.authorize(user.id, rule, refs)
    request.state.user = user
    request.state.user_id = user.id  # read after the response (the ORM object may be detached by then)
    return user
