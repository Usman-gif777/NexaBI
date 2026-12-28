"""Operational overview for administrators and the readiness probe. Counts and statuses only: no workbook data."""

import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.metrics import metrics
from app.models.ai import AIUsage
from app.models.export import Export
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.storage.base import StorageService
from app.storage.local import StorageError


def check_database(db: Session) -> dict:
    t = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        rev = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
        return {"ok": True, "dialect": db.bind.dialect.name if db.bind else "unknown", "revision": rev,
                "latency_ms": round((time.perf_counter() - t) * 1000, 1)}
    except SQLAlchemyError:
        db.rollback()
        return {"ok": False, "error": "The database did not answer."}


def check_storage(storage: StorageService) -> dict:
    try:
        probe = storage.resolve_local_path(f"health/probe-{uuid.uuid4().hex}")  # unique: concurrent probes must not race
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_bytes(b"ok")
        probe.unlink()
        return {"ok": True, "backend": "local"}
    except (OSError, StorageError):
        return {"ok": False, "backend": "local", "error": "Storage is not writable."}


def backup_status(settings: Settings) -> dict:
    d = Path(settings.backup_dir)
    newest: dict | None = None
    if d.is_dir():
        for m in d.glob("*/manifest.json"):
            try:
                data = json.loads(m.read_text())
                if newest is None or data.get("created_at", "") > newest.get("created_at", ""):
                    newest = data
            except (OSError, ValueError):
                continue
    if newest is None:
        return {"configured": d.is_dir(), "last_backup_at": None, "stale": True,
                "note": "No backup found. Run `python -m app.cli backup`."}
    when = datetime.fromisoformat(newest["created_at"])
    stale = datetime.now(UTC) - when > timedelta(hours=settings.backup_max_age_hours)
    return {"configured": True, "last_backup_at": newest["created_at"], "stale": stale,
            "database_kind": newest.get("database_kind")}


def overview(db: Session, settings: Settings, storage: StorageService) -> dict:
    now = datetime.now(UTC)
    users = UserRepository(db)
    day = now - timedelta(days=1)
    export_rows = db.execute(
        select(Export.status, func.count()).where(Export.created_at >= day).group_by(Export.status)
    ).all()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    ai_calls = db.scalar(select(func.count()).select_from(AIUsage).where(AIUsage.created_at >= month_start)) or 0
    return {
        "app": {"name": settings.app_name, "version": settings.app_version, "environment": settings.environment},
        "database": check_database(db),
        "storage": check_storage(storage),
        "backup": backup_status(settings),
        "accounts": {
            "total": db.scalar(select(func.count()).select_from(User)) or 0,
            "admins": users.admin_count(),
            "active_sessions": users.active_session_count(now),
        },
        "exports_last_24h": {status: n for status, n in export_rows},
        "ai": {"enabled": settings.ai_enabled, "requests_this_month": ai_calls},
        "http": metrics.snapshot(),
        "security": {
            "registration": settings.registration_mode,
            "cookie_secure": settings.cookie_secure,
            "trusted_proxy_hops": settings.trusted_proxy_hops,
        },
    }
