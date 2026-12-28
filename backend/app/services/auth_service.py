"""Registration, login, sessions. Messages never reveal whether an email is registered (login) or which part failed."""

import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from app.core import secretbox, totp
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.ratelimit import RateLimiter
from app.core.security import (
    DUMMY_HASH,
    hash_password,
    hash_token,
    new_token,
    tokens_equal,
    verify_password,
)
from app.models.user import AuthSession, PasswordResetToken, User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AdminCreateUser,
    AdminPasswordReset,
    AdminUserUpdate,
    AuthConfig,
    LoginRequest,
    PasswordChange,
    RegisterRequest,
)
from app.services.mailer import send_mail
from app.services.oidc import Claims

logger = logging.getLogger(__name__)

_login_limiter: RateLimiter | None = None


def login_limiter(settings: Settings) -> RateLimiter:
    global _login_limiter
    if _login_limiter is None:
        _login_limiter = RateLimiter(settings.auth_login_max_attempts, settings.auth_login_window_seconds)
    return _login_limiter


class AuthError(AppError):
    status_code = 401
    code = "unauthenticated"


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"


class TooManyAttemptsError(AppError):
    status_code = 429
    code = "too_many_attempts"


class RegistrationClosedError(AppError):
    status_code = 403
    code = "registration_closed"


class SetupCodeError(AppError):
    status_code = 403
    code = "setup_code_invalid"


class PasswordUnchangedError(AppError):
    status_code = 422
    code = "password_unchanged"


class UserNotFoundError(AppError):
    status_code = 404
    code = "not_found"


class MfaRequiredError(AppError):
    status_code = 401
    code = "mfa_required"


class MfaStateError(AppError):
    status_code = 409
    code = "mfa_state"


class LastAdminError(AppError):
    status_code = 409
    code = "last_admin"


class EmailTakenError(AppError):
    status_code = 409
    code = "email_taken"


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class AuthService:
    def __init__(self, repo: UserRepository, settings: Settings) -> None:
        self.repo, self.settings = repo, settings

    def _new_session(self, user: User) -> tuple[str, AuthSession]:
        token = new_token()
        now = datetime.now(UTC)
        s = AuthSession(
            user_id=user.id, token_hash=hash_token(token), created_at=now, last_seen_at=now,
            expires_at=now + timedelta(days=self.settings.auth_session_days),
        )
        self.repo.add_session(s)
        return token, s

    def config(self) -> AuthConfig:
        mode = self.settings.registration_mode
        accounts = self.repo.count() > 0
        open_now = mode == "open" or (mode == "setup" and not accounts and self.settings.setup_token is not None)
        return AuthConfig(
            registration="open" if open_now and mode == "open" else ("setup" if open_now else "closed"),
            setup_code_required=mode == "setup" and not accounts,
            first_account=not accounts,
            password_reset_available=self.settings.email_enabled,
            sso_enabled=self.settings.oidc_enabled,
            sso_label=self.settings.oidc_label if self.settings.oidc_enabled else None,
        )

    def register(self, req: RegisterRequest) -> tuple[User, str, AuthSession, int]:
        """Self-registration, as allowed by AUTH_REGISTRATION (see docs/SHARING_AND_SECURITY.md).

        The first account becomes the administrator and claims the projects that pre-date accounts, but only when that is
        authorised: in development, or with the operator's setup code. The decision is taken after the new row has been
        flushed (which holds SQLite's write lock), so two simultaneous "first" registrations cannot both qualify.
        """
        mode = self.settings.registration_mode
        closed = RegistrationClosedError(
            "Registration is turned off on this server. Ask an administrator to create your account."
        )
        if mode == "closed":
            raise closed
        setup_verified = False
        if mode == "setup":
            if self.repo.count() > 0:
                raise closed
            token = self.settings.setup_token
            if token is None:
                raise RegistrationClosedError(
                    "Registration is turned off. The server operator creates the first account with "
                    "`python -m app.cli create-user --admin` (see docs/SHARING_AND_SECURITY.md)."
                )
            if not req.setup_code or not tokens_equal(req.setup_code.strip(), token):
                raise SetupCodeError("The setup code is not correct.")
            setup_verified = True
        if self.repo.by_email(req.email) is not None:
            raise EmailTakenError("An account with this email already exists.")
        user = User(email=req.email, display_name=req.display_name, password_hash=hash_password(req.password))
        try:
            self.repo.lock_registration()
            self.repo.add(user)
            first = self.repo.count() == 1
            if mode == "setup" and not first:
                self.repo.rollback()
                raise closed
            authorised_first = first and (self.settings.is_development or setup_verified)
            user.is_admin = authorised_first
            claimed = self.repo.claim_unowned_projects(user.id) if authorised_first else 0
            token_value, s = self._new_session(user)
            user.last_login_at = datetime.now(UTC)
            self.repo.commit()
        except IntegrityError as exc:
            self.repo.rollback()
            raise EmailTakenError("An account with this email already exists.") from exc
        logger.info(
            "User registered",
            extra={"context": {"user_id": str(user.id), "admin": user.is_admin, "claimed_projects": claimed}},
        )
        return user, token_value, s, claimed

    def create_user(self, req: AdminCreateUser) -> User:
        """Account creation by an administrator or the CLI. No session is created for the new account."""
        if self.repo.by_email(req.email) is not None:
            raise EmailTakenError("An account with this email already exists.")
        user = User(
            email=req.email, display_name=req.display_name, password_hash=hash_password(req.password),
            is_admin=req.is_admin,
        )
        try:
            self.repo.add(user)
            self.repo.commit()
        except IntegrityError as exc:
            self.repo.rollback()
            raise EmailTakenError("An account with this email already exists.") from exc
        logger.info("User created", extra={"context": {"user_id": str(user.id), "admin": user.is_admin}})
        return user

    def login(self, req: LoginRequest, client_ip: str) -> tuple[User, str, AuthSession]:
        key = f"{req.email}|{client_ip}"
        limiter = login_limiter(self.settings)
        if limiter.blocked(key):
            raise TooManyAttemptsError("Too many failed sign-in attempts. Try again later.")
        user = self.repo.by_email(req.email)
        ok = verify_password(req.password, user.password_hash if user else DUMMY_HASH)
        if user is None or not user.is_active or not ok:
            limiter.allow(key)  # only failures count
            raise AuthError("The email or password is not correct.")
        if user.totp_enabled:
            if not req.mfa_code:
                raise MfaRequiredError("Enter the code from your authenticator app.")  # password was right: not a failure
            if not self._check_second_factor(user, req.mfa_code):
                limiter.allow(key)
                raise AuthError("The email, password or code is not correct.")
        limiter.reset(key)
        token, s = self._new_session(user)
        user.last_login_at = datetime.now(UTC)
        self.repo.commit()
        return user, token, s

    # ------------------------------------------------------------ password reset by e-mail
    def request_password_reset(self, email: str, client_ip: str) -> None:
        """Always looks the same to the caller (no way to learn which addresses have accounts). Throttled per address
        and per IP. Does nothing unless e-mail is configured."""
        limiter = login_limiter(self.settings)
        for key in (f"pwreset|{email}", f"pwreset-ip|{client_ip}"):
            if limiter.blocked(key):
                raise TooManyAttemptsError("Too many requests. Try again later.")
            limiter.allow(key)
        if not self.settings.email_enabled:
            return
        user = self.repo.by_email(email)
        if user is None or not user.is_active:
            return
        token = new_token()
        now = datetime.now(UTC)
        self.repo.add_reset_token(PasswordResetToken(
            user_id=user.id, token_hash=hash_token(token), created_at=now,
            expires_at=now + timedelta(minutes=self.settings.password_reset_minutes),
        ))
        self.repo.commit()
        base = (self.settings.public_base_url or "").rstrip("/")
        send_mail(
            self.settings, user.email, "Reset your NexaBI password",
            "Someone asked to reset the password of your NexaBI account.\n\n"
            f"Open this link within {self.settings.password_reset_minutes} minutes:\n{base}/reset-password?token={token}\n\n"
            "If this was not you, ignore this message: your password has not changed.\n",
        )

    def confirm_password_reset(self, token: str, new_password: str) -> User:
        """One-time token -> new password; every session is signed out. Two-factor (if on) still applies at sign-in."""
        row = self.repo.reset_token_by_hash(hash_token(token))
        now = datetime.now(UTC)
        if row is None or row.used_at is not None or _utc(row.expires_at) <= now:
            raise AuthError("This reset link is not valid any more. Ask for a new one.")
        user = self.repo.get(row.user_id)
        if user is None or not user.is_active:
            raise AuthError("This reset link is not valid any more. Ask for a new one.")
        row.used_at = now
        user.password_hash = hash_password(new_password)
        self.repo.revoke_all_sessions(user.id, now)
        self.repo.commit()
        return user

    # ------------------------------------------------------------ single sign-on (OIDC)
    def sso_login(self, claims: Claims) -> tuple[User, str, AuthSession]:
        """Map a verified identity to an account. Matching is by the provider's stable subject first; an existing account
        with the same e-mail is bound to it once (and never re-bound to a different subject). New people get an ordinary
        non-admin account, and never the first account (that goes through the setup-code gate). Local two-factor is not
        asked: the identity provider is responsible for how the person proved who they are."""
        issuer = (self.settings.oidc_issuer or "").rstrip("/")
        user = self.repo.by_oidc(issuer, claims.subject)
        if user is None:
            user = self.repo.by_email(claims.email)
            if user is not None:
                if user.oidc_subject and (user.oidc_subject != claims.subject or user.oidc_issuer != issuer):
                    raise AuthError("This account is linked to a different single sign-on identity.")
                user.oidc_issuer, user.oidc_subject = issuer, claims.subject
            else:
                if not self.settings.oidc_auto_create or self.repo.count() == 0:
                    raise AuthError("There is no account for this person. Ask an administrator to create one.")
                self.repo.lock_registration()
                user = User(
                    email=claims.email, display_name=claims.name, password_hash=hash_password(secrets.token_urlsafe(32)),
                    oidc_issuer=issuer, oidc_subject=claims.subject,
                )
                try:
                    self.repo.add(user)
                except IntegrityError as exc:
                    self.repo.rollback()
                    raise EmailTakenError("An account with this email already exists.") from exc
        if not user.is_active:
            raise AuthError("This account is turned off.")
        token, s = self._new_session(user)
        user.last_login_at = datetime.now(UTC)
        self.repo.commit()
        return user, token, s

    # ------------------------------------------------------------ two-factor (TOTP)
    @staticmethod
    def _hash_recovery(code: str) -> str:
        return hashlib.sha256(code.strip().lower().replace("-", "").replace(" ", "").encode()).hexdigest()

    def _check_second_factor(self, user: User, code: str) -> bool:
        """An authenticator code (usable once) or an unused recovery code (consumed). Caller commits."""
        if user.totp_secret:
            try:
                secret = secretbox.decrypt(user.totp_secret)
            except secretbox.SecretBoxError:
                secret = None  # key lost: only a recovery code or an administrator reset can get this person in
            step = totp.verify(secret, code, last_step=user.totp_last_step) if secret else None
            if step is not None:
                user.totp_last_step = step
                return True
        digest = self._hash_recovery(code)
        for rc in self.repo.recovery_codes(user.id):
            if rc.used_at is None and hmac.compare_digest(rc.code_hash, digest):
                rc.used_at = datetime.now(UTC)
                return True
        return False

    def mfa_begin(self, user: User) -> tuple[str, str]:
        if user.totp_enabled:
            raise MfaStateError("Two-factor sign-in is already on.")
        secret = totp.new_secret()
        user.totp_secret = secretbox.encrypt(secret)
        user.totp_last_step = None
        self.repo.commit()
        return secret, totp.provisioning_uri(secret, user.email)

    def mfa_enable(self, user: User, code: str) -> list[str]:
        if user.totp_enabled:
            raise MfaStateError("Two-factor sign-in is already on.")
        if not user.totp_secret:
            raise MfaStateError("Start the setup first.")
        key = f"mfa|{user.id}"
        limiter = login_limiter(self.settings)
        if limiter.blocked(key):
            raise TooManyAttemptsError("Too many failed attempts. Try again later.")
        try:
            step = totp.verify(secretbox.decrypt(user.totp_secret), code)
        except secretbox.SecretBoxError:
            step = None
        if step is None:
            limiter.allow(key)
            raise AuthError("That code is not correct.")
        limiter.reset(key)
        user.totp_enabled, user.totp_last_step = True, step
        codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(8)]
        self.repo.replace_recovery_codes(user.id, [self._hash_recovery(c) for c in codes])
        self.repo.commit()
        return codes

    def mfa_disable(self, user: User, password: str, code: str) -> None:
        key = f"mfa|{user.id}"
        limiter = login_limiter(self.settings)
        if limiter.blocked(key):
            raise TooManyAttemptsError("Too many failed attempts. Try again later.")
        if not user.totp_enabled:
            raise MfaStateError("Two-factor sign-in is not on.")
        if not verify_password(password, user.password_hash) or not self._check_second_factor(user, code):
            self.repo.commit()  # keeps replay state if only the password was wrong
            limiter.allow(key)
            raise AuthError("The password or code is not correct.")
        limiter.reset(key)
        self._clear_mfa(user)
        self.repo.commit()

    def _clear_mfa(self, user: User) -> None:
        user.totp_enabled, user.totp_secret, user.totp_last_step = False, None, None
        self.repo.replace_recovery_codes(user.id, [])

    def admin_reset_mfa(self, target_id: uuid.UUID) -> None:
        """Lost phone and recovery codes: an administrator switches it off (and signs the person out everywhere)."""
        user = self.repo.get(target_id)
        if user is None:
            raise UserNotFoundError("Account not found.")
        self._clear_mfa(user)
        self.repo.revoke_all_sessions(user.id, datetime.now(UTC))
        self.repo.commit()

    def user_for_token(self, token: str | None) -> tuple[User, AuthSession] | None:
        if not token:
            return None
        s = self.repo.session_by_hash(hash_token(token))
        now = datetime.now(UTC)
        if s is None or s.revoked_at is not None or _utc(s.expires_at) <= now:
            return None
        user = self.repo.get(s.user_id)
        if user is None or not user.is_active:
            return None
        if (now - _utc(s.last_seen_at)).total_seconds() > 300:  # touch at most every 5 minutes
            s.last_seen_at = now
            self.repo.commit()
        return user, s

    def logout(self, token: str | None) -> None:
        found = self.user_for_token(token)
        if found:
            self.repo.revoke_session(found[1], datetime.now(UTC))
            self.repo.commit()


    # ------------------------------------------------------------ password and account management (Phase 9A)
    def change_password(self, user: User, session: AuthSession, req: PasswordChange) -> None:
        """Own password. The current one must be right (attempts are throttled like logins); every OTHER session of
        the account is signed out so a stolen cookie stops working."""
        key = f"pwchange|{user.id}"
        limiter = login_limiter(self.settings)
        if limiter.blocked(key):
            raise TooManyAttemptsError("Too many failed attempts. Try again later.")
        if not verify_password(req.current_password, user.password_hash):
            limiter.allow(key)
            raise AuthError("The current password is not correct.")
        if req.new_password == req.current_password:
            raise PasswordUnchangedError("Choose a password different from the current one.")
        limiter.reset(key)
        user.password_hash = hash_password(req.new_password)
        self.repo.revoke_all_sessions(user.id, datetime.now(UTC), except_id=session.id)
        self.repo.commit()

    def admin_reset_password(self, target_id: uuid.UUID, req: AdminPasswordReset) -> User:
        user = self.repo.get(target_id)
        if user is None:
            raise UserNotFoundError("Account not found.")
        user.password_hash = hash_password(req.new_password)
        self.repo.revoke_all_sessions(user.id, datetime.now(UTC))
        self.repo.commit()
        return user

    def admin_update_user(self, actor: User, target_id: uuid.UUID, req: AdminUserUpdate) -> User:
        user = self.repo.get(target_id)
        if user is None:
            raise UserNotFoundError("Account not found.")
        losing_admin = user.is_admin and user.is_active and (req.is_admin is False or req.is_active is False)
        if losing_admin and self.repo.admin_count() <= 1:
            raise LastAdminError("There must always be at least one active administrator.")
        if user.id == actor.id and req.is_active is False:
            raise LastAdminError("You cannot deactivate your own account.")
        if req.is_active is not None:
            user.is_active = req.is_active
            if not req.is_active:
                self.repo.revoke_all_sessions(user.id, datetime.now(UTC))
        if req.is_admin is not None:
            user.is_admin = req.is_admin
        self.repo.commit()
        return user
