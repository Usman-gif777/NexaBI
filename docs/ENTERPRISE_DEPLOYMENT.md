# Enterprise deployment (Phase 9)

NexaBI supports two deployments: **local/desktop** (SQLite, one person) and **server** (PostgreSQL, many people).

## Server with Docker Compose
Files: `infrastructure/docker/{docker-compose.yml, backend.Dockerfile, Caddyfile, .env.production.example}` (re-created in 0.9.0: one app image serves the API and the built web app).
```
cp infrastructure/docker/.env.production.example infrastructure/docker/.env     # set NEXABI_DOMAIN, POSTGRES_PASSWORD, AUTH_SETUP_TOKEN
docker compose -f infrastructure/docker/docker-compose.yml --env-file infrastructure/docker/.env up -d --build
```
Only Caddy publishes ports (80/443, automatic HTTPS for a real DNS name). PostgreSQL and the API are on an internal
network. Data survives container restarts in named volumes (`pgdata`, `uploads`, `backups`). **Status:** the compose file
validates (`docker compose config`); the images were **not built or run here (no Docker daemon)**. The same backend was
run directly against PostgreSQL 16 in production mode (see the report).

## Without Docker
`pip install -r backend/requirements.txt`, set environment variables (below), `alembic upgrade head` (also done at
start-up), `uvicorn app.main:app --proxy-headers --no-access-log`, serve `apps/web/dist` and proxy `/api/` from your own
HTTPS reverse proxy. Run **one worker process**: migrations run at start-up and rate limiters/metrics are per process.

## Environment
| Variable | Purpose |
|---|---|
| `ENVIRONMENT=production` | Secure cookies (`__Host-` prefix), registration `setup` mode |
| `DATABASE_URL=postgresql+psycopg://user:pw@host:5432/db` | PostgreSQL (SQLite URL also works) |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS`, `DB_POOL_RECYCLE_SECONDS` | pool (pre-ping is always on) |
| `AUTH_SETUP_TOKEN` | needed once to create the first (administrator) account |
| `AUTH_REGISTRATION=auto/open/closed` | see `docs/SHARING_AND_SECURITY.md` |
| `TRUSTED_PROXY_HOPS=1` | number of reverse proxies in front of the API |
| `UPLOAD_DIR`, `BACKUP_DIR`, `BACKUP_KEEP`, `BACKUP_MAX_AGE_HOURS` | storage and backups |
| `METRICS_TOKEN` | enables `GET /api/v1/metrics` (Prometheus text) for that bearer token; unset = disabled |

## PostgreSQL
Create an empty database and a login role with ownership; set `DATABASE_URL`. Migrations run automatically; never drop
or recreate a production database. Health: `GET /api/v1/health/ready` (200/503, no details) and Administration → System.
Tested: all 13 migrations upgrade a fresh PostgreSQL 16 database, and the **entire** backend suite passes against it
(`NEXABI_TEST_DATABASE_URL=postgresql+psycopg://... pytest`). Not tested: PostgreSQL < 16, managed cloud services, replicas, upgrading a populated production database.
Shared code stays portable (SQLAlchemy `Uuid`, `DateTime(timezone=True)`, no dialect SQL outside migrations).

## Storage
`StorageService` is the single interface (local filesystem today; an object-storage backend can implement it). Expired
exports are removed by TTL; original uploads are never touched by export cleanup. Mount `UPLOAD_DIR` on persistent storage.
**Object storage is not implemented**, only the interface exists.

## Backup and restore
```
python -m app.cli backup --prune            # database dump + uploads.tar.gz + manifest, re-read and verified before it is reported
python -m app.cli verify-backup <folder>    # checksums, SQLite integrity_check / pg_restore --list, archive listing
python -m app.cli restore <folder> --target <NEW empty dir> [--database-url postgresql+psycopg://.../emptydb]
```
* SQLite uses the online backup API (consistent even while writes happen; tested with an open write transaction).
  PostgreSQL uses `pg_dump -Fc` (client tools needed; the password goes in `PGPASSWORD`, never on the command line).
* Exports (`exports/`) are excluded: they expire and can be regenerated.
* Restore never overwrites live data: it writes to a new location (and refuses non-empty targets). Then stop the app, swap
  the paths / point `DATABASE_URL` at the restored database, start, and check Administration → System.
* **Schedule it yourself** (cron / Windows Task Scheduler / a compose sidecar): daily is a sensible minimum; keep copies
  off the server. The admin overview warns when the newest backup is older than `BACKUP_MAX_AGE_HOURS` (default 36).
* Tested: SQLite backup→verify→restore, tamper detection, unsafe-archive refusal, retention; PostgreSQL backup→verify→restore into an empty database.
* Not tested: restore of very large datasets, point-in-time recovery (use PostgreSQL WAL archiving if you need it).

## Administration and monitoring
Administration page (administrators only; every route is `ADMIN` in `api/guard.py`): system health (database, storage,
last backup, sessions, request/error/latency counters, exports, AI usage), accounts (activate/deactivate, grant/revoke
admin, administrator-assisted password reset), audit trail with filters. Counters are in-process (reset on restart; per worker).

## Security notes
No e-mail delivery exists, so password reset is administrator-assisted (the admin sets a new password and hands it over; all
of the person's sessions are signed out). Users change their own password in Settings. The audit trail records sign-in
success/failure, logout, account and role changes, project/data-source/dashboard changes, publishing, exports and downloads,
sharing and public-link actions, and AI connection tests, with actor, target id and outcome only (never passwords, tokens,
keys, bodies or workbook rows). **No SSO/LDAP, no MFA, no organizations/tenants** (see Remaining work). No compliance
certification is claimed.

## Organizations (migration 0014; screen under Administration)

A system administrator creates organizations (`POST /api/v1/admin/organizations`, optionally naming the first organization administrator). Organization administrators (or system administrators) manage members under `/api/v1/organizations/{id}/members` (add, change role, remove; the last administrator cannot be removed or demoted). A project created with `organization_id` stays in that organization: its dashboards can only be shared with members, and sharing or searching for a non-member gives the same answer as for a user that does not exist. Standalone projects behave as before. Public links remain an explicit owner action and are not restricted. Organization and member changes are written to the security audit trail.

Administrators manage organizations and members under Administration; when you create a project you can pick one of your organizations. Removing a member also removes their shares on the organization's dashboards at once. A project's owner can move it into an organization they belong to, or back to personal, from the project's edit dialog (`PUT /projects/{id}/organization`); moving it into an organization removes shares held by people outside it.


## Two-factor sign-in (migration 0015)

Each person can turn on TOTP two-factor sign-in on the Account page (Microsoft/Google Authenticator, Authy…): they type the setup key into the app, confirm with a code, and receive 8 one-time recovery codes (shown once; only SHA-256 hashes are stored). Sign-in then asks for a code after the password; a code works only once, wrong codes count toward the sign-in throttle, and turning it off needs the password plus a code. An administrator can switch it off for someone who lost their phone and recovery codes (this also signs them out everywhere). Limits: there is no QR code (the setup key is typed in); two-factor is optional, not enforced for all users.

## Keyboard shortcuts

Press `g` then `h`/`p`/`d`/`s`/`e`/`a` to jump to a page, `?` for the list. They are disabled while typing in a field.


## Encryption of two-factor secrets (migration 0017)

TOTP secrets are encrypted in the database (Fernet) with `SECRET_KEY` (a Fernet key) or, if unset, a random key file created once at `SECRET_KEY_FILE` (default `storage/secret.key`; the desktop app keeps it in its data folder). **Back this key up with your database backups.** If it is lost, people can still sign in with a recovery code or after an administrator resets their two-factor, but authenticator codes stop working. Secrets written before this version stay readable and are encrypted the next time they are written.

## Password reset by e-mail (migration 0016)

Set `SMTP_HOST`, `SMTP_FROM` and `PUBLIC_BASE_URL` (the address people open, e.g. `https://bi.example.com`); optionally `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_SECURITY` (`starttls`, `ssl` or `none`) and `PASSWORD_RESET_MINUTES` (30). The sign-in page then offers "Forgot your password?". The link works once, expires, and signs the person out everywhere; requests look identical for unknown addresses and are throttled. Tested against an in-process SMTP server only: delivery through a real mail provider has not been tried. Without these settings the feature is off and an administrator resets passwords (Administration).

## Large workbooks

Measured here (2 vCPU container, SQLite): a 150,000-row x 6-column workbook (6.2 MB) took about 26 s to upload and process, and a dashboard with a KPI and a chart evaluated in about 9.7 s the first time and about 0.8 s afterwards (the scanned rows are cached in memory for a short while, bounded to about 4 million cells). Workbooks above the processing limit are still truncated and flagged. These are single-user numbers, not a concurrency guarantee.

## Single sign-on (OpenID Connect, migration 0018)

Set `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` and `PUBLIC_BASE_URL`, and register this redirect URI at your identity provider: `{PUBLIC_BASE_URL}/api/v1/auth/oidc/callback`. Optional: `OIDC_LABEL` (button text), `OIDC_SCOPES`, `OIDC_AUTO_CREATE` (default true), `OIDC_ALLOWED_DOMAINS` (comma-separated e-mail domains). The sign-in page then shows "Sign in with <label>".

How it works: authorization code flow with PKCE and a nonce; the `id_token` must be RS256-signed by a key from the provider's JWKS and is checked for issuer, audience, expiry and nonce. The provider must vouch for the e-mail (`email_verified` must not be false). A person is matched by the provider's stable subject; an existing local account with the same e-mail is bound to that subject once and is never re-bound to a different one. New people get an ordinary non-admin account (the first account of a server can never be created through SSO, so the setup-code gate stays intact). Deactivated accounts stay blocked. Local two-factor is not asked for SSO sign-ins: the identity provider is responsible for how people prove who they are. Failed attempts are logged without tokens and appear in the audit trail as denied.

Verified against an in-process mock identity provider and a local HTTP one only. It has not been tried against Microsoft Entra ID, Google, Okta or Keycloak: expect to check each provider's claim names and consent screens. SAML is not supported. It needs a public HTTPS address, so it does not apply to the portable or desktop single-user bundles.

## Not provided

SAML single sign-on, and an automatic update mechanism for the desktop app (it needs a signing key and update server).
