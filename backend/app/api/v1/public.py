"""Token-addressed, read-only endpoints. No session is needed (or used); the link is the credential.

Never cached, never indexed, no referrer leak. A wrong/expired/revoked token gets a clear, distinct error so the public
page can explain itself, but a token that was never issued is indistinguishable from any other random string.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query, Request, Response

from app.api.deps import PublicServiceDep
from app.api.guard import _client_ip
from app.modules.dashboard_engine.schemas.api import WidgetResult
from app.modules.dashboard_engine.schemas.builder import FilterOptions
from app.schemas.sharing import (
    PublicDashboard,
    PublicResultsRequest,
    PublicWidgetResultsRequest,
)

router = APIRouter(prefix="/public/dashboards", tags=["public"])
Password = Annotated[str | None, Header(alias="X-Share-Password", max_length=200)]


def _headers(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"


@router.get("/{token}", response_model=PublicDashboard)
def public_dashboard(token: str, request: Request, response: Response, svc: PublicServiceDep, password: Password = None) -> PublicDashboard:
    _headers(response)
    link = svc.open(token, password, _client_ip(request), count=True)
    return svc.dashboard(link)


@router.post("/{token}/results")
def public_results(token: str, body: PublicResultsRequest, request: Request, response: Response, svc: PublicServiceDep, password: Password = None) -> dict[str, Any]:
    _headers(response)
    link = svc.open(token, password, _client_ip(request))
    return svc.results_for(link, body)


@router.post("/{token}/widgets/{widget_id}/results", response_model=WidgetResult)
def public_widget_results(token: str, widget_id: uuid.UUID, body: PublicWidgetResultsRequest, request: Request, response: Response,
                          svc: PublicServiceDep, password: Password = None) -> WidgetResult:
    _headers(response)
    link = svc.open(token, password, _client_ip(request))
    return svc.widget_results(link, widget_id, body)


@router.get("/{token}/filter-options", response_model=FilterOptions)
def public_filter_options(
    token: str, request: Request, response: Response, svc: PublicServiceDep, filter_id: uuid.UUID,
    q: Annotated[str | None, Query(max_length=100)] = None, mode: Literal["categories", "range"] = "categories",
    limit: Annotated[int, Query(ge=1, le=200)] = 100, password: Password = None,
) -> FilterOptions:
    _headers(response)
    link = svc.open(token, password, _client_ip(request))
    return svc.filter_options(link, filter_id, q, mode, limit)
