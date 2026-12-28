"""Owner-side sharing: per-user shares and public links, plus the audit trail.

Tokens are random and shown once; only their SHA-256 is stored. Audit rows carry fixed wording, ids and names - never a
password, token or hash.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.ratelimit import RateLimiter
from app.core.security import hash_password, hash_token, new_token
from app.models.sharing import DashboardAccessAudit, DashboardShare, DashboardShareLink
from app.repositories.access_repository import AccessRepository
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.sharing_repository import SharingRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import UserCandidate
from app.schemas.sharing import (
    AuditRead,
    LinkCreate,
    LinkCreated,
    LinkRead,
    LinkStatus,
    LinkUpdate,
    SharesRead,
    ShareUserCreate,
    ShareUserRead,
    ShareUserUpdate,
)

logger = logging.getLogger(__name__)


_candidate_limiter = RateLimiter(30, 60)  # people searches per account per minute (per process)
MIN_SEARCH = 3
MAX_CANDIDATES = 5


class TooManySearchesError(AppError):
    status_code = 429
    code = "too_many_searches"


def mask_email(email: str) -> str:
    """`vera@example.com` -> `v***@example.com`: enough to tell two people apart, not enough to harvest addresses."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


class ShareInvalidError(AppError):
    status_code = 422
    code = "share_invalid"


def _utc(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=UTC)


def link_status(link: DashboardShareLink, now: datetime | None = None) -> LinkStatus:
    now = now or datetime.now(UTC)
    if link.revoked_at is not None:
        return "revoked"
    if not link.enabled:
        return "disabled"
    exp = _utc(link.expires_at)
    if exp is not None and exp <= now:
        return "expired"
    return "active"


class SharingService:
    def __init__(self, repo: SharingRepository, users: UserRepository, access: AccessRepository,
                 orgs: OrganizationRepository | None = None) -> None:
        self.repo, self.users, self.access, self.orgs = repo, users, access, orgs

    def _org_members(self, dashboard_id: uuid.UUID) -> set[uuid.UUID] | None:
        """Members of the organization the dashboard's project belongs to; None for a standalone project."""
        if self.orgs is None:
            return None
        org_id = self.orgs.org_of_dashboard(dashboard_id)
        return None if org_id is None else self.orgs.member_ids(org_id)

    # ------------------------------------------------------------------ audit
    def audit(self, dashboard_id: uuid.UUID, action: str, actor: uuid.UUID | None, *, target: uuid.UUID | None = None,
              link_id: uuid.UUID | None = None, detail: str = "") -> None:
        self.repo.add(DashboardAccessAudit(dashboard_id=dashboard_id, actor_user_id=actor, action=action,
                                           target_user_id=target, link_id=link_id, detail=detail[:300]))

    def _name(self, user_id: uuid.UUID | None) -> str | None:
        u = self.users.get(user_id) if user_id else None
        return u.display_name if u else None

    # ------------------------------------------------------------------ read
    def _link_read(self, link: DashboardShareLink) -> LinkRead:
        return LinkRead(
            id=link.id, status=link_status(link), enabled=link.enabled, has_password=link.password_hash is not None,
            expires_at=link.expires_at, created_at=link.created_at, created_by_name=self._name(link.created_by),
            last_accessed_at=link.last_accessed_at, access_count=link.access_count,
        )

    def read(self, dashboard_id: uuid.UUID) -> SharesRead:
        project = self.access.resolve("dashboard", dashboard_id)
        owner = self.access.project_owner(project.project_id) if project else None
        rows = []
        for s in self.repo.shares_of(dashboard_id):
            u = self.users.get(s.user_id)
            if u is None:
                continue
            rows.append(ShareUserRead(user_id=u.id, email=u.email, display_name=u.display_name, role=s.role,  # type: ignore[arg-type]
                                      shared_by_name=self._name(s.shared_by), created_at=s.created_at, updated_at=s.updated_at))
        return SharesRead(owner_name=self._name(owner), users=rows, links=[self._link_read(x) for x in self.repo.links_of(dashboard_id)])

    # ------------------------------------------------------------------ finding people to share with
    def candidates(self, dashboard_id: uuid.UUID, actor: uuid.UUID, q: str) -> list[UserCandidate]:
        """People the owner of THIS dashboard may share it with. Reached only through the owner-only route, needs
        at least three characters, matches prefixes only, returns at most five, masks e-mail addresses (unless the full
        address was typed) and is rate limited per account."""
        q = q.strip().lower()
        if len(q) < MIN_SEARCH:
            return []
        if not _candidate_limiter.allow(str(actor)):
            raise TooManySearchesError("Too many searches. Wait a minute and try again.")
        have = {sh.user_id for sh in self.repo.shares_of(dashboard_id)}
        out: list[UserCandidate] = []
        members = self._org_members(dashboard_id)
        found = self.users.candidates(q, actor, MAX_CANDIDATES if members is None else 200)
        if members is not None:  # organization dashboards can only be shared inside the organization
            found = [u for u in found if u.id in members][:MAX_CANDIDATES]
        for u in found:
            out.append(
                UserCandidate(
                    id=u.id, display_name=u.display_name, has_access=u.id in have,
                    email_hint=u.email if q == u.email else mask_email(u.email),
                )
            )
        return out

    # ------------------------------------------------------------------ user shares
    def add_user(self, dashboard_id: uuid.UUID, actor: uuid.UUID, body: ShareUserCreate) -> ShareUserRead:
        target = self.users.get(body.user_id)
        if target is None or not target.is_active:
            raise NotFoundError("That user was not found.")  # only existing accounts can be added
        members = self._org_members(dashboard_id)
        if members is not None and target.id not in members:
            raise NotFoundError("That user was not found.")  # same answer: outsiders are not revealed
        if target.id == actor:
            raise ShareInvalidError("You already own this dashboard.")
        if self.repo.share(dashboard_id, target.id) is not None:
            raise ConflictError("This dashboard is already shared with that user. Change their role instead.")
        share = DashboardShare(dashboard_id=dashboard_id, user_id=target.id, role=body.role, shared_by=actor)
        self.repo.add(share)
        self.audit(dashboard_id, "share_granted", actor, target=target.id, detail=f"role={body.role}")
        try:
            self.repo.commit()
        except IntegrityError as exc:
            self.repo.rollback()
            raise ConflictError("This dashboard is already shared with that user.") from exc
        return next(r for r in self.read(dashboard_id).users if r.user_id == target.id)

    def update_user(self, dashboard_id: uuid.UUID, actor: uuid.UUID, user_id: uuid.UUID, body: ShareUserUpdate) -> ShareUserRead:
        share = self.repo.share(dashboard_id, user_id)
        if share is None:
            raise NotFoundError("That user does not have access.")
        if share.role != body.role:
            old, share.role = share.role, body.role
            self.audit(dashboard_id, "share_role_changed", actor, target=user_id, detail=f"{old} -> {body.role}")
            self.repo.commit()
        return next(r for r in self.read(dashboard_id).users if r.user_id == user_id)

    def remove_user(self, dashboard_id: uuid.UUID, actor: uuid.UUID, user_id: uuid.UUID) -> None:
        share = self.repo.share(dashboard_id, user_id)
        if share is None:
            raise NotFoundError("That user does not have access.")
        self.repo.delete(share)
        self.audit(dashboard_id, "share_revoked", actor, target=user_id)
        self.repo.commit()

    # ------------------------------------------------------------------ links
    def _expiry(self, days: int | None) -> datetime | None:
        return datetime.now(UTC) + timedelta(days=days) if days else None

    def _active(self, dashboard_id: uuid.UUID) -> DashboardShareLink | None:
        return next((x for x in self.repo.links_of(dashboard_id) if link_status(x) in ("active", "disabled")), None)

    def create_link(self, dashboard_id: uuid.UUID, actor: uuid.UUID, body: LinkCreate) -> LinkCreated:
        if self._active(dashboard_id) is not None:
            raise ConflictError("This dashboard already has a link. Regenerate it to get a new one, or revoke it first.")
        return self._new_link(dashboard_id, actor, body.expires_in_days, hash_password(body.password) if body.password else None, "link_created")

    def _new_link(self, dashboard_id: uuid.UUID, actor: uuid.UUID, days: int | None, pw_hash: str | None, action: str,
                  expires_at: datetime | None = None) -> LinkCreated:
        token = new_token()
        link = DashboardShareLink(
            dashboard_id=dashboard_id, token_hash=hash_token(token), password_hash=pw_hash,
            expires_at=expires_at if expires_at is not None else self._expiry(days), created_by=actor,
        )
        self.repo.add(link)
        self.repo.db.flush()
        detail = ("password-protected" if pw_hash else "no password") + (", expires" if link.expires_at else ", no expiry")
        self.audit(dashboard_id, action, actor, link_id=link.id, detail=detail)
        self.repo.commit()
        logger.info("Share link created", extra={"context": {"dashboard_id": str(dashboard_id), "link_id": str(link.id)}})
        return LinkCreated(**self._link_read(link).model_dump(), token=token)

    def _owned_link(self, dashboard_id: uuid.UUID, link_id: uuid.UUID) -> DashboardShareLink:
        link = self.repo.link(link_id)
        if link is None or link.dashboard_id != dashboard_id:
            raise NotFoundError("That link was not found.")  # also covers a link of another dashboard (anti-IDOR)
        return link

    def update_link(self, dashboard_id: uuid.UUID, actor: uuid.UUID, link_id: uuid.UUID, body: LinkUpdate) -> LinkRead:
        link = self._owned_link(dashboard_id, link_id)
        if link.revoked_at is not None:
            raise ConflictError("This link was revoked. Create a new one.")
        changes: list[str] = []
        if body.clear_expiry:
            link.expires_at = None
            changes.append("expiry removed")
        elif body.expires_in_days:
            link.expires_at = self._expiry(body.expires_in_days)
            changes.append("expiry changed")
        if body.clear_password:
            link.password_hash = None
            changes.append("password removed")
        elif body.password:
            link.password_hash = hash_password(body.password)
            changes.append("password set")
        if body.enabled is not None and body.enabled != link.enabled:
            link.enabled = body.enabled
            changes.append("enabled" if body.enabled else "disabled")
        if changes:
            self.audit(dashboard_id, "link_updated", actor, link_id=link.id, detail="; ".join(changes))
            self.repo.commit()
        return self._link_read(link)

    def revoke_link(self, dashboard_id: uuid.UUID, actor: uuid.UUID, link_id: uuid.UUID) -> None:
        link = self._owned_link(dashboard_id, link_id)
        if link.revoked_at is None:
            link.revoked_at = datetime.now(UTC)
            self.audit(dashboard_id, "link_revoked", actor, link_id=link.id)
            self.repo.commit()

    def regenerate_link(self, dashboard_id: uuid.UUID, actor: uuid.UUID, link_id: uuid.UUID) -> LinkCreated:
        """A new token with the same expiry/password settings; the old URL stops working immediately."""
        old = self._owned_link(dashboard_id, link_id)
        if old.revoked_at is not None:
            raise ConflictError("This link was revoked. Create a new one.")
        old.revoked_at = datetime.now(UTC)
        self.audit(dashboard_id, "link_revoked", actor, link_id=old.id, detail="replaced by a new link")
        return self._new_link(dashboard_id, actor, None, old.password_hash, "link_regenerated", expires_at=old.expires_at)

    # ------------------------------------------------------------------ audit
    def audit_trail(self, dashboard_id: uuid.UUID, limit: int = 100) -> list[AuditRead]:
        return [
            AuditRead(id=a.id, action=a.action, actor_name=self._name(a.actor_user_id), target_name=self._name(a.target_user_id),
                      detail=a.detail, created_at=a.created_at)
            for a in self.repo.audit_of(dashboard_id, limit)
        ]
