from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NexaBI"
    app_version: str = "0.9.0"
    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = f"sqlite:///{(REPO_ROOT / 'storage' / 'dashboard_maker.db').as_posix()}"
    # Managed upload storage. Relative paths resolve against the repo root.
    upload_dir: str = str(REPO_ROOT / "storage" / "uploads")
    max_upload_size_mb: int = 50
    # Excel data engine limits (Phase 2)
    max_process_rows: int = 200_000  # rows analysed per worksheet; more is reported as truncated
    max_process_columns: int = 256
    max_worksheets: int = 50
    processing_timeout_seconds: int = 120
    max_preview_page_size: int = 200
    default_preview_page_size: int = 50
    # Connection pool (server databases such as PostgreSQL; ignored for SQLite)
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout_seconds: int = Field(default=30, ge=1, le=300)
    db_pool_recycle_seconds: int = Field(default=1800, ge=30)
    # Accounts and sessions (Phase 7C)
    auth_session_days: int = Field(default=14, ge=1, le=90)
    auth_cookie_name: str = "nexabi_session"
    # None = automatic: Secure outside development, plain HTTP cookies only for local development.
    auth_cookie_secure: bool | None = None
    auth_allow_insecure_cookies: bool = False  # escape hatch for a non-HTTPS staging box; never for production
    # Who may create an account on their own: "auto" (open in development, otherwise first account only, with the
    # setup token), "open", or "closed" (accounts are created by an administrator or the CLI).
    auth_registration: Literal["auto", "open", "closed"] = "auto"
    auth_registration_enabled: bool | None = None  # legacy switch: false = closed, true = open
    auth_setup_token: SecretStr | None = None  # authorises the first account (and the legacy-project claim) outside development
    # Number of reverse proxies in front of the app whose X-Forwarded-For entry is trusted (0 = none).
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)
    auth_login_max_attempts: int = Field(default=8, ge=1)  # failed logins per email+IP per window
    auth_login_window_seconds: int = Field(default=900, ge=1)
    public_rate_limit: int = Field(default=120, ge=1)  # public-link requests per IP+token per window
    public_rate_window_seconds: int = Field(default=60, ge=1)
    public_password_max_attempts: int = Field(default=8, ge=1)
    # E-mail (password reset). Off unless a server, a sender and the public address of this app are all set.
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    public_base_url: str | None = None  # e.g. https://bi.example.com : the address people open; used in reset links
    password_reset_minutes: int = Field(default=30, ge=5, le=1440)

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host and self.smtp_from and self.public_base_url)

    # Single sign-on with OpenID Connect (authorization code + PKCE). On only when issuer, client id/secret and
    # PUBLIC_BASE_URL are all set. The redirect URI to register at the identity provider is
    # {PUBLIC_BASE_URL}/api/v1/auth/oidc/callback
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: SecretStr | None = None
    oidc_scopes: str = "openid email profile"
    oidc_label: str = Field(default="single sign-on", max_length=60)
    oidc_auto_create: bool = True  # create an ordinary (non-admin) account on a person's first SSO sign-in
    oidc_allowed_domains: Annotated[list[str], NoDecode] = []  # e-mail domains allowed; empty = any the provider vouches for

    @field_validator("oidc_allowed_domains", mode="before")
    @classmethod
    def split_domains(cls, v):  # type: ignore[no-untyped-def]
        if isinstance(v, str):
            return [d.strip().lower() for d in v.split(",") if d.strip()]
        return [d.lower() for d in v]

    @property
    def oidc_enabled(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_client_id and self.oidc_client_secret and self.public_base_url)

    # BI calculation engine (Phase 3)
    calculation_timeout_seconds: int = 60
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # AI foundation (Phase 6). Everything here is server-side configuration: the key never reaches the
    # browser, an API response or a log line. AI is off unless AI_ENABLED=true *and* a key is set.
    ai_enabled: bool = False
    ai_provider: str = "deepseek"
    ai_model: str = Field(default="deepseek-flash", min_length=1, max_length=80)
    ai_base_url: str = "https://api.deepseek.com"
    deepseek_api_key: SecretStr | None = None
    ai_request_timeout_seconds: float = Field(default=60, gt=0, le=600)
    ai_max_output_tokens: int = Field(default=2048, ge=1, le=65_536)
    ai_monthly_budget_usd: Decimal = Field(default=Decimal("5.00"), ge=0)
    ai_max_requests_per_day: int = Field(default=100, ge=0)
    ai_max_request_tokens: int = Field(default=12_000, ge=1)
    ai_max_retries: int = Field(default=1, ge=0, le=3)
    ai_retry_backoff_seconds: float = Field(default=0.5, ge=0, le=30)
    ai_max_context_tokens: int = Field(default=6000, ge=500, le=100_000)
    ai_max_conversation_messages: int = Field(default=12, ge=2, le=100)
    ai_explain_results: bool = True  # send a bounded verified result to the model for a plain-language explanation
    ai_max_response_chars: int = Field(default=60_000, ge=1000)
    # Exports (Phase 7)
    export_ttl_minutes: int = Field(default=60, ge=1, le=10_080)  # generated files are deleted after this
    export_max_bytes: int = Field(default=100 * 1024 * 1024, ge=1024)
    export_max_concurrent: int = Field(default=2, ge=1, le=16)  # renders running at once; extra requests get 429
    export_timeout_seconds: int = Field(default=90, ge=5, le=900)
    # Desktop shell (Phase 8): the bundled backend listens on loopback only and refuses callers without the launch secret.
    desktop_launch_secret: SecretStr | None = None
    static_dir: str | None = None  # built frontend served by the backend itself (same origin: cookies just work)
    # Operations (Phase 9)
    backup_dir: str = str(REPO_ROOT / "storage" / "backups")
    # Key that encrypts secrets stored in the database (two-factor secrets). SECRET_KEY (a Fernet key) wins; otherwise a
    # random key is created once in this file. Back the file up together with the database backups.
    secret_key: SecretStr | None = None
    secret_key_file: str = str(REPO_ROOT / "storage" / "secret.key")
    backup_keep: int = Field(default=7, ge=1, le=3650)  # newest backups kept by `app.cli backup --prune`
    backup_max_age_hours: int = Field(default=36, ge=1)  # the admin overview warns when the newest backup is older
    metrics_token: SecretStr | None = None  # enables GET /metrics (Prometheus text) for a bearer token; unset = disabled
    ai_connection_test_max_tokens: int = Field(default=32, ge=1, le=256)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                import json

                return json.loads(text)
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def check_cookie_security(self) -> "Settings":
        if not self.is_development and self.auth_cookie_secure is False and not self.auth_allow_insecure_cookies:
            raise ValueError(
                "AUTH_COOKIE_SECURE=false is only allowed in development. Serve NexaBI over HTTPS, or set "
                "AUTH_ALLOW_INSECURE_COOKIES=true if you really are on a private non-HTTPS network."
            )
        return self

    @property
    def is_development(self) -> bool:
        return self.environment.strip().lower() in {"development", "dev", "local", "test", "desktop"}

    @property
    def cookie_secure(self) -> bool:
        return self.auth_cookie_secure if self.auth_cookie_secure is not None else not self.is_development

    @property
    def session_cookie_name(self) -> str:
        """Secure cookies use the `__Host-` prefix: the browser then refuses them unless Secure, Path=/ and host-only."""
        return f"__Host-{self.auth_cookie_name}" if self.cookie_secure else self.auth_cookie_name

    @property
    def registration_mode(self) -> Literal["open", "closed", "setup"]:
        if self.auth_registration_enabled is not None:
            return "open" if self.auth_registration_enabled else "closed"
        if self.auth_registration == "auto":
            return "open" if self.is_development else "setup"
        return self.auth_registration

    @property
    def setup_token(self) -> str | None:
        raw = self.auth_setup_token.get_secret_value().strip() if self.auth_setup_token else ""
        return raw or None

    @field_validator("ai_provider")
    @classmethod
    def normalise_provider(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("ai_base_url")
    @classmethod
    def check_base_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        scheme_ok = value.startswith(("https://", "http://"))
        authority = value.split("://", 1)[-1].split("/", 1)[0]
        if not scheme_ok or "@" in authority:
            raise ValueError("AI_BASE_URL must be an http(s) URL without credentials")
        return value

    @property
    def deepseek_key(self) -> str | None:
        """The key as a plain string, or None when unset/blank. Only the provider should call this."""
        raw = self.deepseek_api_key.get_secret_value().strip() if self.deepseek_api_key else ""
        return raw or None

    @field_validator("upload_dir")
    @classmethod
    def absolutize_upload_dir(cls, value: str) -> str:
        path = Path(value)
        return str(path if path.is_absolute() else (REPO_ROOT / path).resolve())

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @field_validator("database_url")
    @classmethod
    def absolutize_sqlite_path(cls, value: str) -> str:
        """Resolve relative SQLite paths against the repo root so the DB location
        does not depend on the working directory the server is started from."""
        prefix = "sqlite:///"
        if value.startswith(prefix) and not value.startswith("sqlite:////") and ":memory:" not in value:
            raw = value[len(prefix):]
            path = Path(raw)
            if not path.is_absolute() and not (len(raw) > 1 and raw[1] == ":"):
                return f"{prefix}{(REPO_ROOT / path).resolve().as_posix()}"
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
