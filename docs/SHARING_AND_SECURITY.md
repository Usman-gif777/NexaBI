# Accounts, sharing and access control (Phase 7C)

## Why accounts exist
Sharing needs identities. Phase 7 therefore adds a **minimal** auth foundation: local accounts, password login with
sessions, project ownership and per-dashboard Viewer/Editor shares. It is not an enterprise identity system (no SSO,
MFA, password reset e-mail, organisations or admin console — those belong to a later phase).

## Model
- **Owner**: owns the project. Full control, including publish, settings, sharing and public links.
- **Editor** (per-dashboard share): view, refresh, edit and save the dashboard, export. No publish, settings, sharing.
- **Viewer** (per-dashboard share): view and export. No edit, refresh, publish or share.
- **Public link** (anyone with the link): read-only view of one dashboard, no account.

| Action | Owner | Editor | Viewer | Link visitor |
| --- | :-: | :-: | :-: | :-: |
| View dashboard / results | yes | yes | yes | yes (read-only) |
| Export | yes | yes | yes | no |
| Edit, save, refresh, AI-edit proposal | yes | yes | no | no |
| Publish/unpublish, settings, delete | yes | no | no | no |
| Manage user shares and public link | yes | no | no | no |
| Project data sources, worksheets, KPIs, project AI | yes | no | no | no |

Shared users can read only the worksheets, KPIs and measures that dashboards shared with them use. Editors therefore
cannot add widgets from worksheets that are not already on the dashboard.

## Enforcement (backend)
Every route in the guarded routers passes `authorize` (`app/api/guard.py`) with a `RULES` table of
`(method, path) → required role`. It is **deny-by-default**: a test fails if any route is unclassified. Unknown ids
and ids the caller cannot see return the **same** generic `404 "The requested resource was not found."`, so existence
of a private dashboard is not revealed; a too-low role on a visible resource returns `403`. List endpoints only
return rows the caller can see. Direct-id access (IDOR), cross-project ids and role-escalation attempts are tested.

## Accounts and sessions
Passwords are hashed with scrypt (stdlib). A login creates a random session token in the `nexabi_session` cookie
(`HttpOnly`, `SameSite=Lax`, `Secure` when `AUTH_COOKIE_SECURE=true`); only its SHA-256 is stored. Unsafe methods
require a same-origin `Origin`. Failed logins are throttled per e-mail+IP. The first account registered claims the
pre-existing (ownerless) projects, so upgrading keeps all data reachable. Set `AUTH_REGISTRATION_ENABLED=false` to
close registration once your people have accounts.

## Public links
- Token: 256 bits from `secrets`, shown **once** at creation/regeneration; only its SHA-256 is stored; never logged.
- One live link per dashboard; optional expiry and optional password (scrypt; sent as `X-Share-Password`, never in
  the URL, re-verified on every call). Pause/resume, revoke and regenerate (old link dies immediately).
- Links work for drafts the owner chose to share; deleting the dashboard deletes its links.
- The public API (`/api/v1/public/dashboards/{token}…`) returns only the saved dashboard, computed server-side from
  its saved filters. Internal ids, file names, storage paths and traces are stripped. Responses are `no-store`,
  `noindex`, `no-referrer`. A token that was never issued looks like any other invalid token.
- Throttling per IP+link, and per IP+link for wrong passwords (`429 rate_limited`).
- Viewer UI: `/shared/:token`, outside the workspace layout, read-only (no edit/share/export/refresh controls), states
  for invalid / revoked / expired / paused / password required / wrong password / rate limited; light/dark/mobile.

## Audit
`dashboard_access_audit` records link created/regenerated/revoked/updated, access granted/changed/revoked, export
requested and public access, with actor and target names and a short detail. **Never** passwords or tokens. Owners see
it under Share → Activity.

## API
User shares: `GET/POST /dashboards/{id}/shares[/users]`, `PUT/DELETE /dashboards/{id}/shares/users/{user_id}`.
Links: `POST /dashboards/{id}/shares/links`, `PATCH|DELETE /dashboards/{id}/shares/links/{link_id}`,
`POST …/regenerate`. `GET /dashboards/{id}/shares/audit`, `GET /dashboards/{id}/access` (caller's role),
`GET /users/search?q=` (existing users only, ≥2 chars, ≤8 results). Auth: `/auth/register|login|logout|me`.
Public: `GET /public/dashboards/{token}`, `POST …/results`, `POST …/widgets/{id}/results`, `GET …/filter-options`.

## Configuration
`AUTH_SESSION_DAYS` (14), `AUTH_COOKIE_NAME`, `AUTH_COOKIE_SECURE` (false for local HTTP; **true behind HTTPS**),
`AUTH_REGISTRATION_ENABLED` (true), `AUTH_LOGIN_MAX_ATTEMPTS` (8), `AUTH_LOGIN_WINDOW_SECONDS` (900),
`PUBLIC_RATE_LIMIT` (120 per window), `PUBLIC_RATE_WINDOW_SECONDS` (60), `PUBLIC_PASSWORD_MAX_ATTEMPTS` (8),
`CORS_ORIGINS` (JSON list or comma-separated; credentials are allowed only for listed origins).

## Migrations
`0009_exports`, `0010_accounts` (users, auth_sessions, `projects.owner_id`; existing projects stay ownerless until the
first account registers and claims them), `0011_sharing` (dashboard_shares, dashboard_share_links,
dashboard_access_audit). Apply with `alembic upgrade head` (back up `nexabi.db` first). All three downgrade cleanly
(`alembic downgrade 0008`); downgrading drops accounts/shares/links/audit/exports but keeps projects and dashboards.
Up/down/up with data is covered by `tests/test_migrations.py`.

## Known limitations
- Rate limiters are in-process (per worker); behind several workers the effective limit multiplies.
- The user search shows name and e-mail of any account to any signed-in user (≥2 chars, ≤8 results).
- AI settings/usage endpoints are global: any signed-in user can see them. Shared users cannot use project-level AI.
- Registration is open unless disabled. No password reset, MFA, SSO, teams or organisations.
- The public viewer shows the owner's saved filters read-only (no interactive filters, cross-filter or drill) although
  the API supports saved-filter selection.
- Sessions use SameSite=Lax cookies; for a cross-site deployment configure HTTPS, `AUTH_COOKIE_SECURE=true` and
  CORS origins deliberately.
- Sharing is by e-mail search of existing users only; there are no invitations to people without an account.


---

# Phase 7.1 – Security review changes

## Administrators and first-account setup
- `users.is_admin` (migration `0012`). The **first authorised account** becomes administrator; migration 0012 marks the
  oldest existing account admin so upgraded installs keep a working admin. `python -m app.cli grant-admin|revoke-admin --email X`
  (the last admin cannot be revoked).
- **Project ownership is never claimed implicitly any more.** Existing projects without an owner are invisible to everyone until
  claimed. The first authorised account claims them in the same transaction as its creation (decided after its row is flushed,
  so two simultaneous registrations cannot both win). Later accounts claim nothing; nothing can be claimed twice.
  Manual claim: `python -m app.cli claim-legacy-projects --email X [--yes]` (single transaction, idempotent).
- "Authorised" = development environment, or a correct `AUTH_SETUP_TOKEN` (setup code).

## Registration modes (`AUTH_REGISTRATION`)
| Mode | Behaviour |
|---|---|
| `auto` (default) | `open` in development/local/test; otherwise `setup` |
| `setup` | only the first account, only with the setup code. With no `AUTH_SETUP_TOKEN` registration is closed |
| `open` | anyone may register; the first account is admin/claimant only in development or with the setup code |
| `closed` | no self-registration; administrators create accounts (`POST /admin/users`, `python -m app.cli create-user`) |

Local development needs no configuration. `GET /auth/config` tells the login page which mode applies (no secrets). The
owner cannot be locked out: CLI account creation and admin grants work while registration is closed.

## Cookies and HTTPS
Session cookie: HttpOnly, SameSite=Lax, `Secure` + `__Host-` name prefix outside development (automatic). Setting
`AUTH_COOKIE_SECURE=false` outside development is refused at start-up unless `AUTH_ALLOW_INSECURE_COOKIES=true`. Terminate
HTTPS at your proxy, forward `X-Forwarded-For`, and set `TRUSTED_PROXY_HOPS` to the number of proxies you control; with 0 the
header is ignored (rate limits then key on the socket address). Browsers drop Secure cookies on plain HTTP, so use HTTPS
(or `localhost`, which browsers treat as secure for development) in production-like setups.

## People search
`GET /users/search` was removed. Owners use `GET /dashboards/{id}/shares/candidates?q=`: at least 3 characters, prefix
matching only, at most 5 results, masked emails (`v***@example.com`) unless the full address was typed, inactive accounts and
the owner excluded, 30 searches/minute/account.

## AI privacy
AI configuration (`/ai/status`, `/ai/test-connection`) is administrator-only. Other users get `GET /ai/availability`
(`{available}` only). Usage rows carry `user_id`; non-admins see only their own usage and figures. Limits stay global.
Legacy usage rows without a user are visible to administrators only.

## Public viewer
Intentionally read-only: it shows the owner's saved filters (as chips) and tables can be paged/sorted. Viewer-chosen filters,
cross-filtering and drill-down are **not** offered. The backend already accepts saved-filter selections on the public results
endpoint (forged ones are rejected), but the UI for it was **deferred** to keep the public surface minimal. No editing,
publishing, sharing, internal ids or traces are exposed.

## Remaining limitations
- Export downloads are authorised per dashboard (any viewer of that dashboard can fetch its export by id), not per creator.
- Rate limiters and the throttle are in-process (single worker); use a shared store before scaling to several workers.
- Setup code travels once over HTTPS; there is no email-based password reset or multi-factor authentication.
