from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app.api.deps import DbSession
from app.core.config import get_settings
from app.core.metrics import metrics
from app.core.security import tokens_equal
from app.services import system_service
from app.storage.base import StorageService
from app.storage.deps import get_storage

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", app_name=settings.app_name, version=settings.app_version)


class Ready(BaseModel):
    status: str
    database: bool
    storage: bool


@router.get("/health/ready", response_model=Ready)
def ready(response: Response, db: DbSession, storage: Annotated[StorageService, Depends(get_storage)]) -> Ready:
    """Readiness probe: can this instance serve requests (database answers, storage writable)? No details leak."""
    d = system_service.check_database(db)["ok"]
    s = system_service.check_storage(storage)["ok"]
    if not (d and s):
        response.status_code = 503
    return Ready(status="ok" if d and s else "unavailable", database=d, storage=s)


@router.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
def prometheus(authorization: Annotated[str | None, Header()] = None) -> str:
    """Prometheus text format. Off unless METRICS_TOKEN is set; then needs `Authorization: Bearer <token>`."""
    from app.core.exceptions import AppError

    class _NotFound(AppError):
        status_code = 404
        code = "not_found"

    token = get_settings().metrics_token
    given = (authorization or "").removeprefix("Bearer ").strip()
    if token is None or not token.get_secret_value() or not tokens_equal(given, token.get_secret_value()):
        raise _NotFound("Not found.")
    return metrics.prometheus()
