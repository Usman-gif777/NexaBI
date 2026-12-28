import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app.api.router import api_router
from app.core.config import BACKEND_DIR, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import metrics
from app.services.audit_log import AUDITED
from app.services.audit_log import record as audit_record
from app.storage.deps import get_storage

logger = logging.getLogger(__name__)


def _template(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None) or "unmatched"  # never the raw path: it can hold ids and tokens
    return path.removeprefix("/api/v1")


def run_migrations() -> None:
    """Bring the database schema up to date via Alembic (never create_all)."""
    settings = get_settings()
    if settings.database_url.startswith("sqlite:///") and ":memory:" not in settings.database_url:
        Path(settings.database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    run_migrations()
    logger.info("Database migrations applied")
    get_storage().purge_trash()  # finish any cleanup interrupted by a crash
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    @app.middleware("http")
    async def observe(request: Request, call_next):  # type: ignore[no-untyped-def]
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            metrics.observe(_template(request), 500, time.perf_counter() - started)
            raise
        status = response.status_code
        template = _template(request)
        metrics.observe(template, status, time.perf_counter() - started)
        action = AUDITED.get((request.method, template))
        if action:
            actor = getattr(request.state, "audit_actor", None)
            actor = actor or getattr(request.state, "user_id", None)
            await run_in_threadpool(audit_record, action, getattr(request.state, "audit_status", status), actor, {k: str(v) for k, v in request.path_params.items()})
        return response

    register_exception_handlers(app)
    app.include_router(api_router)
    if settings.static_dir:  # desktop: the backend serves the built frontend (registered last so /api wins)
        from app.desktop import mount_frontend

        mount_frontend(app, settings.static_dir)
    if settings.desktop_launch_secret:
        from app.desktop import install_launch_guard

        install_launch_guard(app, settings.desktop_launch_secret.get_secret_value(), None)
    return app


app = create_app()
