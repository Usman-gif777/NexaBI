"""Application audit trail: which route templates are audited, and how rows are written/read.

Recording happens in one place (the HTTP middleware in `app/main.py`) so a new route cannot forget it silently: audited
routes are listed here. Only the route TEMPLATE's path parameters (resource ids) are stored, never bodies or secrets.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.audit import SecurityAudit

logger = logging.getLogger(__name__)

# (method, route template without /api/v1) -> action code. Reads are deliberately not audited, except the sensitive ones.
AUDITED: dict[tuple[str, str], str] = {
    ("POST", "/auth/login"): "auth.login",
    ("POST", "/auth/logout"): "auth.logout",
    ("POST", "/auth/register"): "auth.register",
    ("POST", "/auth/password"): "auth.password_change",
    ("POST", "/auth/password-reset/confirm"): "auth.password_reset_confirm",
    ("GET", "/auth/oidc/callback"): "auth.sso_login",
    ("POST", "/auth/mfa/enable"): "auth.mfa_enable",
    ("POST", "/auth/mfa/disable"): "auth.mfa_disable",
    ("POST", "/admin/users/{user_id}/reset-mfa"): "user.mfa_reset",
    ("POST", "/admin/users"): "user.create",
    ("PATCH", "/admin/users/{user_id}"): "user.update",
    ("POST", "/admin/users/{user_id}/reset-password"): "user.password_reset",
    ("POST", "/projects"): "project.create",
    ("POST", "/admin/organizations"): "org.create",
    ("PUT", "/projects/{project_id}/organization"): "project.move",
    ("POST", "/organizations/{org_id}/members"): "org.member_add",
    ("PUT", "/organizations/{org_id}/members/{member_id}"): "org.member_role",
    ("DELETE", "/organizations/{org_id}/members/{member_id}"): "org.member_remove",
    ("DELETE", "/projects/{project_id}"): "project.delete",
    ("POST", "/projects/{project_id}/data-sources"): "data_source.upload",
    ("DELETE", "/data-sources/{data_source_id}"): "data_source.delete",
    ("GET", "/data-sources/{data_source_id}/download"): "data_source.download",
    ("POST", "/dashboards"): "dashboard.create",
    ("PUT", "/dashboards/{dashboard_id}/document"): "dashboard.save",
    ("DELETE", "/dashboards/{dashboard_id}"): "dashboard.delete",
    ("POST", "/dashboards/{dashboard_id}/publish"): "dashboard.publish",
    ("POST", "/dashboards/{dashboard_id}/export"): "export.create",
    ("GET", "/exports/{export_id}/download"): "export.download",
    ("POST", "/dashboards/{dashboard_id}/shares/users"): "share.add_user",
    ("PUT", "/dashboards/{dashboard_id}/shares/users/{share_user_id}"): "share.change_role",
    ("DELETE", "/dashboards/{dashboard_id}/shares/users/{share_user_id}"): "share.remove_user",
    ("POST", "/dashboards/{dashboard_id}/shares/links"): "link.create",
    ("PATCH", "/dashboards/{dashboard_id}/shares/links/{link_id}"): "link.update",
    ("POST", "/dashboards/{dashboard_id}/shares/links/{link_id}/regenerate"): "link.regenerate",
    ("DELETE", "/dashboards/{dashboard_id}/shares/links/{link_id}"): "link.revoke",
    ("POST", "/ai/test-connection"): "ai.test_connection",
    ("POST", "/ai/dashboard/generate"): "ai.generate_dashboard",
    ("POST", "/dashboard-templates/{template_id}/apply"): "dashboard.from_template",
}
RESOURCE_PARAMS = ("dashboard_id", "project_id", "data_source_id", "export_id", "user_id", "link_id")


def outcome_for(status: int) -> str:
    if status < 400:
        return "success"
    return "denied" if status in (401, 403, 404, 429) else "failed"


def record(
    action: str, status: int, actor_id: uuid.UUID | None, params: dict[str, str] | None = None
) -> None:
    kind = target = None
    for name in RESOURCE_PARAMS:
        if params and name in params:
            kind, target = name.removesuffix("_id"), str(params[name])[:64]
            break
    try:
        with SessionLocal() as db:
            db.add(SecurityAudit(actor_id=actor_id, action=action, target_kind=kind, target_id=target,
                                 outcome=outcome_for(status), status_code=status))
            db.commit()
    except Exception:  # auditing must never break the request that was already served
        logger.exception("Could not write an audit row")


def query(
    db: Session, *, action: str | None, actor_id: uuid.UUID | None, outcome: str | None,
    before: datetime | None, limit: int,
) -> list[SecurityAudit]:
    stmt = select(SecurityAudit).order_by(SecurityAudit.created_at.desc(), SecurityAudit.id)
    if action:
        stmt = stmt.where(SecurityAudit.action.like(f"{action}%"))
    if actor_id:
        stmt = stmt.where(SecurityAudit.actor_id == actor_id)
    if outcome:
        stmt = stmt.where(SecurityAudit.outcome == outcome)
    if before:
        stmt = stmt.where(SecurityAudit.created_at < before)
    return list(db.scalars(stmt.limit(limit)).all())
