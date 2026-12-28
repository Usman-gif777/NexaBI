"""Backup, verification and restore (SQLite and PostgreSQL) for operators. Pure functions, no web code.

A backup is a directory holding the database dump, a tarball of uploaded workbooks and a manifest with SHA-256 sums.
`verify_backup` re-reads everything (checksums, database integrity, archive listing): a file merely existing proves nothing.
Generated exports (`exports/`) are deliberately excluded: they expire and can be regenerated from the saved dashboards.
Restore never overwrites the live installation: it writes into a NEW target and the operator swaps it in (docs/BACKUP_AND_RESTORE.md).
"""

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import Settings

SKIP_TOP = {".tmp", ".trash", "exports", "health"}


class BackupError(Exception):
    pass


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _kind(url: str) -> str:
    return "sqlite" if url.startswith("sqlite") else "postgresql"


def _pg_env_args(url: str) -> tuple[dict[str, str], list[str]]:
    """Connection parts for the libpq tools. The password travels in PGPASSWORD, never on the command line."""
    u = make_url(url)
    env = dict(os.environ)
    if u.password:
        env["PGPASSWORD"] = u.password
    args = ["-h", u.host or "localhost", "-p", str(u.port or 5432), "-U", u.username or "postgres"]
    return env, [*args, u.database or ""]  # last element is the database name


def _tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise BackupError(f"`{name}` was not found. Install the PostgreSQL client tools to back up a PostgreSQL database.")
    return found


def _alembic_revision_sqlite(path: Path) -> str | None:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT version_num FROM alembic_version").fetchone()
        return row[0] if row else None
    finally:
        con.close()


def create_backup(settings: Settings, out_root: Path, *, now: datetime | None = None) -> Path:
    now = now or datetime.now(UTC)
    target = out_root / f"nexabi-{now.strftime('%Y%m%dT%H%M%SZ')}"
    if target.exists():
        raise BackupError("A backup with this timestamp already exists.")
    target.mkdir(parents=True)
    files: dict[str, dict] = {}
    try:
        kind = _kind(settings.database_url)
        if kind == "sqlite":
            src = Path(make_url(settings.database_url).database or "")
            if not src.is_file():
                raise BackupError("The SQLite database file was not found.")
            dest = target / "database.sqlite"
            # The online backup API copies a consistent snapshot even while the app is writing (a plain file copy would not).
            s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
            d = sqlite3.connect(dest)
            try:
                s.backup(d)
            finally:
                d.close()
                s.close()
            revision = _alembic_revision_sqlite(dest)
        else:
            dest = target / "database.pgdump"
            env, a = _pg_env_args(settings.database_url)
            r = subprocess.run([_tool("pg_dump"), "-Fc", "-f", str(dest), *a[:-1], a[-1]], env=env, capture_output=True, text=True, check=False)
            if r.returncode != 0:
                raise BackupError("pg_dump failed (check the database URL and permissions).")
            revision = None
        files[dest.name] = {"sha256": _sha(dest), "size": dest.stat().st_size}

        up = Path(settings.upload_dir)
        arc = target / "uploads.tar.gz"
        with tarfile.open(arc, "w:gz") as tar:
            if up.is_dir():
                for child in sorted(up.iterdir()):
                    if child.name not in SKIP_TOP:
                        tar.add(child, arcname=child.name)
        files[arc.name] = {"sha256": _sha(arc), "size": arc.stat().st_size}

        manifest = {
            "format": 1, "created_at": now.isoformat(), "app_version": settings.app_version,
            "database_kind": kind, "alembic_revision": revision, "files": files,
            "excluded": sorted(SKIP_TOP),
        }
        (target / "manifest.json").write_text(json.dumps(manifest, indent=2))
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)  # never leave a half-written backup that looks usable
        raise
    return target


def verify_backup(backup: Path) -> dict:
    """Raises BackupError on any problem; returns a short report when the backup is sound."""
    mf = backup / "manifest.json"
    if not mf.is_file():
        raise BackupError("manifest.json is missing.")
    m = json.loads(mf.read_text())
    for name, info in m["files"].items():
        p = backup / name
        if not p.is_file() or _sha(p) != info["sha256"]:
            raise BackupError(f"{name} is missing or does not match its checksum.")
    report = {"database_kind": m["database_kind"], "created_at": m["created_at"]}
    if m["database_kind"] == "sqlite":
        con = sqlite3.connect(f"file:{backup / 'database.sqlite'}?mode=ro", uri=True)
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("The SQLite database failed its integrity check.")
            report["tables"] = con.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            report["users"] = con.execute("SELECT count(*) FROM users").fetchone()[0]
        finally:
            con.close()
    else:
        r = subprocess.run([_tool("pg_restore"), "--list", str(backup / "database.pgdump")], capture_output=True, text=True, check=False)
        if r.returncode != 0:
            raise BackupError("The PostgreSQL dump cannot be read.")
        report["toc_entries"] = len(r.stdout.splitlines())
    with tarfile.open(backup / "uploads.tar.gz") as tar:
        report["upload_files"] = sum(1 for t in tar if t.isfile())
    return report


def restore_backup(backup: Path, target: Path, *, database_url: str | None = None) -> dict:
    """Restore into NEW locations: `target/uploads` (+ `target/database.sqlite`, or the empty PostgreSQL database named by
    `database_url`). Refuses to write into anything that already holds data."""
    verify_backup(backup)
    m = json.loads((backup / "manifest.json").read_text())
    uploads = target / "uploads"
    if uploads.exists() and any(uploads.iterdir()):
        raise BackupError("The target uploads folder is not empty. Restore into a new, empty location.")
    uploads.mkdir(parents=True, exist_ok=True)
    with tarfile.open(backup / "uploads.tar.gz") as tar:
        root = uploads.resolve()
        members = []
        for t in tar:
            dest = (uploads / t.name).resolve()
            if not (t.isfile() or t.isdir()) or not dest.is_relative_to(root):
                raise BackupError("The archive contains an unsafe entry; nothing was restored.")
            members.append(t)
        tar.extractall(uploads, members=members, filter="data")
    if m["database_kind"] == "sqlite":
        dest = target / "database.sqlite"
        if dest.exists():
            raise BackupError("The target database file already exists.")
        shutil.copy2(backup / "database.sqlite", dest)
        return {"database": str(dest), "uploads": str(uploads)}
    if not database_url or _kind(database_url) != "postgresql":
        raise BackupError("Restoring a PostgreSQL backup needs --database-url of an EMPTY target database.")
    env, a = _pg_env_args(database_url)
    probe = subprocess.run(
        [_tool("psql"), *a[:-1], "-d", a[-1], "-tA", "-c", "select count(*) from information_schema.tables where table_schema='public'"],
        env=env, capture_output=True, text=True, check=False,
    )
    if probe.returncode != 0 or probe.stdout.strip() != "0":
        raise BackupError("The target PostgreSQL database must exist and be empty.")
    r = subprocess.run([_tool("pg_restore"), "--no-owner", *a[:-1], "-d", a[-1], str(backup / "database.pgdump")], env=env, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise BackupError("pg_restore failed.")
    return {"database": "postgresql", "uploads": str(uploads)}


def prune(out_root: Path, keep: int) -> list[str]:
    """Delete the oldest VERIFIED-format backup folders beyond `keep` (only folders that contain a manifest)."""
    dirs = sorted(d for d in out_root.glob("nexabi-*") if (d / "manifest.json").is_file())
    removed = []
    for d in dirs[:-keep] if keep else dirs:
        shutil.rmtree(d)
        removed.append(d.name)
    return removed
