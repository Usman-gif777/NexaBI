"""Entry point of the bundled backend ("sidecar") started by the Tauri shell. Also runnable from source for testing:

    NEXABI_LAUNCH_SECRET=... python desktop_main.py --data-dir ~/nexabi-data --static-dir ../apps/web/dist

Everything is configured through the data directory + environment BEFORE the application is imported. User data lives under
the data directory (never next to the program), and only one backend may use a data directory at a time.
"""

import argparse
import logging
import logging.handlers
import os
import socket
import sys
from pathlib import Path

LOCK_NAME = "backend.lock"


def acquire_lock(data_dir: Path):  # type: ignore[no-untyped-def]
    """An exclusive OS lock held for the life of the process (released by the OS even after a crash)."""
    f = open(data_dir / LOCK_NAME, "a+")  # noqa: SIM115 - kept open on purpose
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def pick_port(preferred: int) -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", preferred))
        return s.getsockname()[1]


def configure_environment(data_dir: Path, static_dir: str | None) -> None:
    for sub in ("uploads", "logs", "backups", "tmp"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ENVIRONMENT", "desktop")
    os.environ["DATABASE_URL"] = f"sqlite:///{(data_dir / 'nexabi.db').as_posix()}"
    os.environ["UPLOAD_DIR"] = str(data_dir / "uploads")
    os.environ["BACKUP_DIR"] = str(data_dir / "backups")
    os.environ["SECRET_KEY_FILE"] = str(data_dir / "secret.key")
    os.environ["CORS_ORIGINS"] = "[]"
    os.environ.setdefault("AI_ENABLED", "false")
    if static_dir:
        os.environ["STATIC_DIR"] = static_dir
    # user-level settings file (AI key etc.) may live in the data dir; never in the install folder
    env_file = data_dir / "config.env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--port", type=int, default=0, help="0 = any free port")
    ap.add_argument("--static-dir")
    args = ap.parse_args(argv)
    if not os.environ.get("NEXABI_LAUNCH_SECRET") or len(os.environ["NEXABI_LAUNCH_SECRET"]) < 24:
        print("NEXABI_LAUNCH_SECRET (24+ characters) is required.", file=sys.stderr)
        return 2
    os.environ["DESKTOP_LAUNCH_SECRET"] = os.environ["NEXABI_LAUNCH_SECRET"]
    data_dir = Path(args.data_dir).expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    lock = acquire_lock(data_dir)
    if lock is None:
        print("Another NexaBI backend is already using this data folder.", file=sys.stderr)
        return 3
    configure_environment(data_dir, args.static_dir)
    port = pick_port(args.port)

    import uvicorn

    from app.main import create_app

    handler = logging.handlers.RotatingFileHandler(data_dir / "logs" / "backend.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    logging.getLogger().addHandler(handler)
    app = create_app()
    # the secret is in the environment only for this process; drop it from the visible environment of children
    config = uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False, log_config=None)
    server = uvicorn.Server(config)
    from app.desktop import install_shutdown

    install_shutdown(app, lambda: setattr(server, "should_exit", True))
    orig_startup = server.startup

    async def startup(sockets=None):  # type: ignore[no-untyped-def]
        await orig_startup(sockets)
        if server.started:
            print(f"NEXABI_READY port={port}", flush=True)

    server.startup = startup  # type: ignore[method-assign]
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
