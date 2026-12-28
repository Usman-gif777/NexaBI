"""Desktop (Tauri) support: launch-secret gate for the loopback backend and same-origin static frontend serving.

Why the backend serves the frontend: the desktop window then loads `http://127.0.0.1:<port>/`, the same origin as the API, so
the session cookie, CSRF origin check and CORS rules behave exactly as on the web. Nothing here applies unless
`DESKTOP_LAUNCH_SECRET` / `STATIC_DIR` are configured, so the web deployment is unchanged.

Threat addressed: another process on the same PC (or a web page using DNS rebinding) calling the local API. Every request must
carry the launch secret (header) or the cookie that `/__launch?secret=...` hands out. The secret is random per launch, lives in
the memory of the Tauri process and the backend's environment, and is never written to disk or logged.
"""

import hashlib
import hmac
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

HEADER = b"x-nexabi-launch-secret"
COOKIE = "nexabi_launch"


def _proof(secret: str) -> str:
    return hashlib.sha256(b"nexabi-desktop|" + secret.encode()).hexdigest()


class LaunchGuard:
    """Pure ASGI middleware: 403 unless the caller proves it knows the launch secret."""

    def __init__(self, app: ASGIApp, secret: str, allowed_hosts: set[str]) -> None:
        self.app, self.secret, self.proof, self.hosts = app, secret, _proof(secret), allowed_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k: v for k, v in scope["headers"]}
        host = headers.get(b"host", b"").decode().lower()
        ok_host = host.rsplit(":", 1)[0] in self.hosts if host.count(":") == 1 else host in self.hosts  # name only; any port
        given = headers.get(HEADER, b"").decode()
        cookie = ""
        for part in headers.get(b"cookie", b"").decode().split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE:
                cookie = v
        authed = hmac.compare_digest(given, self.secret) or hmac.compare_digest(cookie, self.proof)
        if scope["type"] == "http" and scope["path"] == "/__launch" and ok_host:
            qs = scope.get("query_string", b"").decode()
            supplied = dict(p.split("=", 1) for p in qs.split("&") if "=" in p).get("secret", "")
            if hmac.compare_digest(supplied, self.secret):
                resp: Response = RedirectResponse("/", status_code=303)
                resp.set_cookie(COOKIE, self.proof, httponly=True, samesite="strict", path="/")
                await resp(scope, receive, send)
                return
        if not (ok_host and authed):
            resp = JSONResponse({"error": {"code": "forbidden", "message": "This server belongs to the NexaBI desktop app."}}, 403)
            await resp(scope, receive, send)
            return
        await self.app(scope, receive, send)


def install_launch_guard(app: FastAPI, secret: str, port: int | None = None) -> None:
    """`port` is unused: only the host NAME matters for DNS-rebinding defence (the socket is bound to loopback anyway)."""
    app.add_middleware(LaunchGuard, secret=secret, allowed_hosts={"127.0.0.1", "localhost"})


def install_shutdown(app: FastAPI, request_exit) -> None:  # type: ignore[no-untyped-def]
    """`POST /__shutdown` lets the desktop shell stop the backend gracefully (uvicorn finishes in-flight work, SQLite closes).
    It is only reachable through the launch guard, so it is not an unauthenticated kill switch."""

    @app.post("/__shutdown", include_in_schema=False)
    def shutdown() -> dict:
        request_exit()
        return {"stopping": True}


def mount_frontend(app: FastAPI, static_dir: str) -> None:
    """Serve the built SPA (index.html fallback for client-side routes). API paths are never shadowed."""
    root = Path(static_dir).resolve()
    index = root / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> Response:
        if full_path.startswith("api/"):
            return JSONResponse({"error": {"code": "not_found", "message": "Not found."}}, 404)
        candidate = (root / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index)
