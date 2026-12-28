"""The read-only view behind a share link.

A token proves nothing but "someone has this URL", so every call re-checks the link (exists, not revoked, not
disabled, not expired, password if set) and serves ONLY what the owner put on the dashboard: results are computed by the
BI engine from the saved dashboard, filters are chosen from the saved filter list, and internal ids / file names / traces
are stripped. Nothing here can write.
"""

import logging
import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.core.ratelimit import RateLimiter
from app.core.security import hash_token, verify_password
from app.exports.data import selections_from_saved
from app.models.sharing import DashboardShareLink
from app.modules.dashboard_engine.schemas.api import (
    ResultsRequest,
    SourceInfo,
    WidgetResult,
    WidgetResultsRequest,
)
from app.modules.dashboard_engine.schemas.builder import (
    FilterOptions,
    FilterOptionsRequest,
)
from app.modules.dashboard_engine.schemas.selection import (
    FilterDefinitionRead,
    FilterSelection,
)
from app.modules.dashboard_engine.services.dashboard_service import DashboardService
from app.modules.dashboard_engine.services.filter_options_service import (
    FilterOptionsService,
)
from app.modules.dashboard_engine.services.results_service import (
    DashboardResultsService,
)
from app.repositories.dashboard_repository import DashboardRepository
from app.repositories.sharing_repository import SharingRepository
from app.schemas.sharing import (
    PublicDashboard,
    PublicFilter,
    PublicPage,
    PublicResultsRequest,
    PublicWidget,
    PublicWidgetResultsRequest,
)
from app.services.sharing_service import SharingService, link_status

logger = logging.getLogger(__name__)


class LinkError(AppError):
    status_code = 404
    code = "link_invalid"


class LinkGoneError(LinkError):
    status_code = 410


class LinkInvalid(LinkError):
    code = "link_invalid"


class LinkRevoked(LinkGoneError):
    code = "link_revoked"


class LinkExpired(LinkGoneError):
    code = "link_expired"


class LinkDisabled(LinkGoneError):
    code = "link_disabled"


class PasswordRequired(LinkError):
    status_code = 401
    code = "link_password_required"


class PasswordInvalid(LinkError):
    status_code = 401
    code = "link_password_invalid"


class RateLimited(LinkError):
    status_code = 429
    code = "rate_limited"


_ip_limiter: RateLimiter | None = None
_pw_limiter: RateLimiter | None = None


def _limiters(s: Settings) -> tuple[RateLimiter, RateLimiter]:
    global _ip_limiter, _pw_limiter
    if _ip_limiter is None:
        _ip_limiter = RateLimiter(s.public_rate_limit, s.public_rate_window_seconds)
    if _pw_limiter is None:
        _pw_limiter = RateLimiter(s.public_password_max_attempts, s.auth_login_window_seconds)
    return _ip_limiter, _pw_limiter


def reset_public_limiters() -> None:
    for limiter in (_ip_limiter, _pw_limiter):
        if limiter is not None:
            limiter.reset()


class PublicService:
    def __init__(self, repo: SharingRepository, sharing: SharingService, dashboards: DashboardService, results: DashboardResultsService,
                 options: FilterOptionsService, dash_repo: DashboardRepository, settings: Settings) -> None:
        self.repo, self.sharing, self.dashboards, self.results = repo, sharing, dashboards, results
        self.options, self.dash_repo, self.settings = options, dash_repo, settings

    # ------------------------------------------------------------------ the gate
    def open(self, token: str, password: str | None, client_ip: str, *, count: bool = False) -> DashboardShareLink:
        ip_limit, pw_limit = _limiters(self.settings)
        if not ip_limit.allow(client_ip):  # also what makes token guessing impractical
            raise RateLimited("Too many requests. Please slow down.")
        link = self.repo.link_by_hash(hash_token(token)) if 20 <= len(token) <= 100 else None
        if link is None:
            raise LinkInvalid("This link is not valid. Check the address or ask the owner for a new link.")
        state = link_status(link)
        if state == "revoked":
            raise LinkRevoked("This link was revoked by the owner.")
        if state == "disabled":
            raise LinkDisabled("The owner has turned this link off.")
        if state == "expired":
            raise LinkExpired("This link has expired. Ask the owner for a new one.")
        if link.password_hash:
            key = f"{client_ip}|{link.id}"
            if pw_limit.blocked(key):
                raise RateLimited("Too many wrong passwords. Try again later.")
            if not password:
                raise PasswordRequired("This dashboard is password protected.")
            if not verify_password(password, link.password_hash):
                pw_limit.allow(key)  # only failures count
                raise PasswordInvalid("That password is not correct.")
            pw_limit.reset(key)
        if count:
            self.repo.touch_link(link, datetime.now(UTC))
            self.sharing.audit(link.dashboard_id, "public_access", None, link_id=link.id)
            self.repo.commit()
        return link

    # ------------------------------------------------------------------ content
    def dashboard(self, link: DashboardShareLink) -> PublicDashboard:
        d = self.dashboards.read(link.dashboard_id)
        pages = [
            PublicPage(
                id=p.id, name=p.name, description=p.description, position=p.position,
                widgets=[PublicWidget(id=w.id, title=w.title, description=w.description, visualization_type=w.visualization_type,
                                      configuration=w.configuration, layout_configuration=w.layout_configuration, position=w.position)
                         for w in p.widgets],
            )
            for p in d.pages
        ]
        filters = [PublicFilter(id=f.id, title=f.title, filter_type=f.filter_type, scope=f.scope, page_id=f.page_id,
                                widget_id=f.widget_id, default_value=f.default_value) for f in d.filters]
        return PublicDashboard(name=d.name, description=d.description, last_refreshed_at=d.last_refreshed_at, pages=pages,
                               filters=filters, link_expires_at=link.expires_at)

    def _selections(self, link: DashboardShareLink, chosen: list) -> list[FilterSelection]:
        """Saved filters with the viewer's values laid over their defaults; the viewer can only pick from saved filters."""
        d = self.dashboards.read(link.dashboard_id)
        by_id: dict[uuid.UUID, FilterDefinitionRead] = {f.id: f for f in d.filters}
        for c in chosen:
            if c.filter_id not in by_id:
                raise NotFoundError("That filter does not exist on this dashboard.")
            by_id[c.filter_id] = by_id[c.filter_id].model_copy(update={"default_value": c.value})
        sels, _ = selections_from_saved(list(by_id.values()))
        return sels

    @staticmethod
    def _clean(w: WidgetResult) -> WidgetResult:
        """Strip what only the owner needs: file/worksheet names, calculation traces."""
        src = SourceInfo(worksheet_id=None, worksheet_name=None, data_source_filename=None, available=w.source.available,
                         reason="The data is unavailable." if not w.source.available else None)
        return w.model_copy(update={"source": src, "calculations": []})

    def results_for(self, link: DashboardShareLink, req: PublicResultsRequest) -> dict:
        res = self.results.results(link.dashboard_id, ResultsRequest(page_id=req.page_id, selections=self._selections(link, req.filters)))
        return {
            "page_id": res.page_id, "widgets": [self._clean(w) for w in res.widgets],
            "warnings": [{"widget_id": w.widget_id, "widget_title": w.widget_title, "severity": w.severity, "message": w.message} for w in res.warnings],
            "calculated_at": res.calculated_at, "summary": res.summary,
        }

    def widget_results(self, link: DashboardShareLink, widget_id: uuid.UUID, req: PublicWidgetResultsRequest) -> WidgetResult:
        w = self.dash_repo.get_widget(widget_id)
        if w is None or w.page.dashboard_id != link.dashboard_id:
            raise NotFoundError("That widget was not found.")
        inner = WidgetResultsRequest(selections=self._selections(link, req.filters), table_page=req.table_page,
                                     table_page_size=req.table_page_size, table_sort=req.table_sort, table_sort_dir=req.table_sort_dir)
        return self._clean(self.results.widget_results(widget_id, inner))

    def filter_options(self, link: DashboardShareLink, filter_id: uuid.UUID, q: str | None, mode: str, limit: int) -> FilterOptions:
        d = self.dashboards.read(link.dashboard_id)
        f = next((x for x in d.filters if x.id == filter_id), None)
        if f is None or f.worksheet_id is None:
            raise NotFoundError("That filter does not exist on this dashboard.")
        return self.options.options(FilterOptionsRequest(worksheet_id=f.worksheet_id, column_id=f.column_id, q=q, mode=mode, limit=limit))  # type: ignore[arg-type]

