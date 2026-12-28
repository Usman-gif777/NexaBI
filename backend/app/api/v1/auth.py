import logging
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Request, Response

from app.api.guard import AuthServiceDep, CurrentUser, _client_ip
from app.core.config import Settings, get_settings
from app.schemas.auth import (
    AuthConfig,
    LoginRequest,
    MfaCode,
    MfaDisable,
    MfaEnabled,
    MfaSetup,
    PasswordChange,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    SessionRead,
    UserRead,
)

router = APIRouter(tags=["auth"])
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        settings.session_cookie_name, token, max_age=settings.auth_session_days * 86400, httponly=True,
        samesite="lax", secure=settings.cookie_secure, path="/",
    )


@router.post("/auth/register", response_model=SessionRead, status_code=201)
def register(body: RegisterRequest, response: Response, request: Request, auth: AuthServiceDep, settings: SettingsDep) -> SessionRead:
    from app.api.guard import _origin_ok
    from app.services.auth_service import ForbiddenError

    if not _origin_ok(request, settings):
        raise ForbiddenError("This request came from an untrusted origin.")
    user, token, session, claimed = auth.register(body)
    request.state.audit_actor = user.id
    _set_cookie(response, settings, token)
    return SessionRead(user=UserRead.model_validate(user), claimed_projects=claimed, expires_at=session.expires_at)


@router.post("/auth/login", response_model=SessionRead)
def login(body: LoginRequest, response: Response, request: Request, auth: AuthServiceDep, settings: SettingsDep) -> SessionRead:
    from app.api.guard import _origin_ok
    from app.services.auth_service import ForbiddenError

    if not _origin_ok(request, settings):
        raise ForbiddenError("This request came from an untrusted origin.")
    user, token, session = auth.login(body, _client_ip(request))
    request.state.audit_actor = user.id
    _set_cookie(response, settings, token)
    return SessionRead(user=UserRead.model_validate(user), expires_at=session.expires_at)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, auth: AuthServiceDep, settings: SettingsDep) -> Response:
    found = auth.user_for_token(request.cookies.get(settings.session_cookie_name))
    if found:
        request.state.audit_actor = found[0].id
    auth.logout(request.cookies.get(settings.session_cookie_name))
    response = Response(status_code=204)
    response.delete_cookie(
        settings.session_cookie_name, path="/", httponly=True, samesite="lax", secure=settings.cookie_secure
    )
    return response


@router.get("/auth/me", response_model=UserRead)
def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.get("/auth/config", response_model=AuthConfig)
def auth_config(auth: AuthServiceDep) -> AuthConfig:
    """Public: how accounts can be created here (drives the sign-in page)."""
    return auth.config()


@router.post("/auth/password", status_code=204)
def change_password(body: PasswordChange, request: Request, user: CurrentUser, auth: AuthServiceDep, settings: SettingsDep) -> None:
    """Change your own password. Other sessions of this account are signed out; this one stays."""
    found = auth.user_for_token(request.cookies.get(settings.session_cookie_name))
    assert found is not None  # CurrentUser already verified the session
    request.state.audit_actor = user.id
    auth.change_password(user, found[1], body)


@router.post("/auth/mfa/setup", response_model=MfaSetup)
def mfa_setup(request: Request, user: CurrentUser, auth: AuthServiceDep) -> MfaSetup:
    """Start two-factor setup: returns the secret once so it can be added to an authenticator app."""
    request.state.audit_actor = user.id
    secret, uri = auth.mfa_begin(user)
    return MfaSetup(secret=secret, otpauth_uri=uri)


@router.post("/auth/mfa/enable", response_model=MfaEnabled)
def mfa_enable(body: MfaCode, request: Request, user: CurrentUser, auth: AuthServiceDep) -> MfaEnabled:
    request.state.audit_actor = user.id
    return MfaEnabled(recovery_codes=auth.mfa_enable(user, body.code))


@router.post("/auth/mfa/disable", status_code=204)
def mfa_disable(body: MfaDisable, request: Request, user: CurrentUser, auth: AuthServiceDep) -> None:
    request.state.audit_actor = user.id
    auth.mfa_disable(user, body.password, body.code)


@router.post("/auth/password-reset/request", status_code=202)
def password_reset_request(body: PasswordResetRequest, request: Request, auth: AuthServiceDep, settings: SettingsDep) -> dict[str, str]:
    """Same answer whether or not the address has an account (or e-mail is configured)."""
    from app.api.guard import _origin_ok
    from app.services.auth_service import ForbiddenError

    if not _origin_ok(request, settings):
        raise ForbiddenError("This request came from an untrusted origin.")
    auth.request_password_reset(body.email, _client_ip(request))
    return {"status": "If that address has an account, a reset link has been sent."}


@router.post("/auth/password-reset/confirm", status_code=204)
def password_reset_confirm(body: PasswordResetConfirm, request: Request, auth: AuthServiceDep, settings: SettingsDep) -> None:
    from app.api.guard import _origin_ok
    from app.services.auth_service import ForbiddenError

    if not _origin_ok(request, settings):
        raise ForbiddenError("This request came from an untrusted origin.")
    user = auth.confirm_password_reset(body.token, body.new_password)
    request.state.audit_actor = user.id


# ---------------------------------------------------------------------------------------------- single sign-on (OIDC)
OIDC_COOKIE = "nexabi_oidc"
OIDC_PATH = "/api/v1/auth/oidc"


def _home(settings: Settings, query: str = "") -> str:
    return f"{(settings.public_base_url or '').rstrip('/')}/{query}"


@router.get("/auth/oidc/login", include_in_schema=False)
def oidc_login(settings: SettingsDep) -> Response:
    from fastapi.responses import RedirectResponse

    from app.core.exceptions import NotFoundError
    from app.services.oidc import OidcClient, OidcError

    if not settings.oidc_enabled:
        raise NotFoundError("Single sign-on is not set up on this server.")
    try:
        url, sealed = OidcClient(settings).start()
    except (OidcError, httpx.HTTPError, ValueError, KeyError):  # provider unreachable or misconfigured
        logging.getLogger(__name__).warning("SSO start failed")
        return RedirectResponse(_home(settings, "?sso_error=1"), status_code=302)
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(OIDC_COOKIE, sealed, max_age=600, httponly=True, samesite="lax", secure=settings.cookie_secure, path=OIDC_PATH)
    return resp


@router.get("/auth/oidc/callback", include_in_schema=False)
def oidc_callback(request: Request, auth: AuthServiceDep, settings: SettingsDep, code: str = "", state: str = "") -> Response:
    from fastapi.responses import RedirectResponse

    from app.core.exceptions import AppError, NotFoundError
    from app.services.oidc import OidcClient, OidcError

    if not settings.oidc_enabled:
        raise NotFoundError("Single sign-on is not set up on this server.")
    failed = RedirectResponse(_home(settings, "?sso_error=1"), status_code=302)
    failed.delete_cookie(OIDC_COOKIE, path=OIDC_PATH)
    if not code or not state:
        request.state.audit_status = 401
        return failed
    try:
        claims = OidcClient(settings).finish(code, state, request.cookies.get(OIDC_COOKIE))
        user, token, _ = auth.sso_login(claims)
    except (OidcError, AppError, httpx.HTTPError, ValueError, KeyError) as exc:
        request.state.audit_status = 401  # the redirect itself is a 302; the audit trail must say the sign-in was refused
        logging.getLogger(__name__).warning("SSO sign-in refused: %s", type(exc).__name__ if not isinstance(exc, OidcError) else exc)
        return failed
    request.state.audit_actor = user.id
    resp = RedirectResponse(_home(settings), status_code=302)
    resp.delete_cookie(OIDC_COOKIE, path=OIDC_PATH)
    _set_cookie(resp, settings, token)
    return resp
