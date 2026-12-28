import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import MAX_PASSWORD, MIN_PASSWORD

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 254 or not _EMAIL.match(v):
        raise ValueError("must be a valid email address")
    return v


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)
    # Only needed for the first account outside development (AUTH_SETUP_TOKEN). Never stored or logged.
    setup_code: str | None = Field(default=None, max_length=200)

    _e = field_validator("email")(_email)

    @field_validator("display_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1, max_length=MAX_PASSWORD)
    mfa_code: str | None = Field(default=None, max_length=32)  # authenticator code or a recovery code

    _e = field_validator("email")(_email)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    is_admin: bool = False
    mfa_enabled: bool = False


class SessionRead(BaseModel):
    user: UserRead
    claimed_projects: int = 0  # projects that pre-dated accounts and were assigned to this first account
    expires_at: datetime


class AuthConfig(BaseModel):
    """What the sign-in page needs to know. Public: it says how accounts are created, nothing about who has one."""

    registration: Literal["open", "setup", "closed"]
    setup_code_required: bool
    first_account: bool  # no account exists yet
    password_reset_available: bool = False  # e-mail is configured on this server
    sso_enabled: bool = False
    sso_label: str | None = None


class AdminCreateUser(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)
    is_admin: bool = False

    _e = field_validator("email")(_email)

    @field_validator("display_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class UserCandidate(BaseModel):
    """A possible person to share with. The e-mail is masked unless the owner typed the full address."""

    id: uuid.UUID
    display_name: str
    email_hint: str
    has_access: bool


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD)
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)


class AdminPasswordReset(BaseModel):
    """Administrator-assisted reset (no e-mail infrastructure): the admin sets a new password and hands it over
    out of band; the person should change it after signing in. All their sessions are signed out."""

    model_config = ConfigDict(extra="forbid")

    new_password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)


class AdminUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool | None = None
    is_admin: bool | None = None


class AdminUserRead(UserRead):
    is_active: bool = True
    created_at: datetime | None = None
    last_login_at: datetime | None = None


class MfaSetup(BaseModel):
    secret: str
    otpauth_uri: str


class MfaCode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=6, max_length=32)


class MfaDisable(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=MAX_PASSWORD)
    code: str = Field(min_length=6, max_length=32)


class MfaEnabled(BaseModel):
    recovery_codes: list[str]  # shown once; only hashes are stored


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str

    _e = field_validator("email")(_email)


class PasswordResetConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)
