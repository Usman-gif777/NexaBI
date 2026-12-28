# Architecture

## Overview

Monorepo with a React SPA (`apps/web`) talking JSON over HTTP to a FastAPI service (`backend`),
which persists to SQLite through SQLAlchemy 2 and Alembic.

## Backend

Layered: `api/v1` (HTTP routes) → `services` (business rules) → `repositories` (queries) →
`models` (ORM). `schemas` hold Pydantic request/response models. `core` has settings, structured
JSON logging and error handling; `db` has the engine/session and declarative base.

- **Schema is migration-managed.** The app runs `alembic upgrade head` on startup. `create_all` is never used.
- **Portable DB.** Project ids are `Uuid`, timestamps are timezone-aware, constraints are
  portable CHECKs, Alembic uses batch mode for SQLite. Only `DATABASE_URL` changes for PostgreSQL.
- **Relative SQLite paths** resolve against the repo root so the DB location is independent of the working directory.
- **Errors** use one envelope: `{"error": {"code", "message", "details?"}}`.
- Project `PUT` is a full replacement (all fields required except description/status defaults).

## Frontend

- Server state: TanStack Query. Client state: Zustand (theme, sidebar), persisted in localStorage.
- Forms: React Hook Form + Zod. API access only through `lib/api-client.ts`.
- UI primitives in `components/ui` follow the shadcn/ui pattern (Radix + Tailwind + cva), copied into the repo.
- Design tokens are CSS variables in `src/index.css` (light and dark). Components use semantic
  classes (`bg-card`, `text-muted-foreground`), never raw colours.
- Code is organised by feature (`features/projects`) with shared layout/common components.
- Placeholder pages never fake behaviour; `AvailabilityBadge` states which phase delivers a feature.

## Deviations from the original layout

- `packages/*` sub-folders are not created yet (the brief asks to avoid empty modules); see `packages/README.md`.
- Added a `projects/:projectId` route for project details, and `api/deps.py` for dependency wiring.
- The sidebar is labelled "AI Builder" and "Exports" (short) while page titles use the full names.
- Native `<select>` is used for dropdown form fields instead of a Radix Select.

## Phase 1: data sources and storage

- **Model.** `data_sources` (migration `0002`): FK to `projects` with `ON DELETE CASCADE`, unique
  `(project_id, content_hash)` for duplicate detection, unique `storage_key`, CHECK constraints.
  File bytes are never stored in the database.
- **Storage abstraction.** `app/storage/base.py` defines `StorageService` (save, exists, size,
  open, delete, stage_delete, resolve path). `LocalStorageService` implements it under
  `storage/uploads/`. Keys are `projects/{project_id}/{file_id}.{ext}`; filenames are generated,
  the client's name is metadata only. Every key is resolved and checked to stay inside the root.
  Cloud storage means a new implementation of the same interface.
- **Upload flow** (`DataSourceService.upload`): sanitise name → check extension → stream to a temp
  file enforcing the size limit → atomic move → validate signature (XLSX zip structure, XLS OLE
  header, CSV text) → duplicate check → insert row. Any failure removes the stored file.
- **Safe deletes.** Deleting a project or data source first *stages* files (atomic rename into
  `.trash/`), then deletes rows in one transaction. On DB failure files are restored; on success
  the quarantine is purged. If the purge fails the API returns an error (not a false success) and
  the leftovers are purged on the next backend start.
- **API surface.** Responses never include storage paths, stored filenames or hashes. Downloads
  go through a data-source ID only, as `attachment` with `nosniff`.
- **Project stats.** `data_source_count` and `total_file_size` are computed from the database on
  every read, so they cannot drift.
- **Deliberate limits.** Upload validation checks that a file *is* the claimed format; it does
  not parse worksheets (that is Phase 2, below) and is not malware scanning.

## Phase 2: Excel Data Engine

- **Module** `app/modules/ingestion/`: `readers/` (common `SheetReader` interface: `list_sheets`,
  `read_sample`, `scan`; `ExcelReader` = openpyxl read-only, `XlsReader` = xlrd, `CsvReader` = stdlib
  `csv` with encoding/delimiter detection) and pure analysis `services/` (`header_detection`,
  `column_detection`, `type_inference`, `profiling_service`, `ingestion_service.analyze_sheet`).
  Nothing in the module touches the database; `WorksheetService` persists results via
  `WorksheetRepository`. CSV uses the csv module rather than `pandas.read_csv` because title rows and
  ragged records make pandas guess; pandas is used for numeric statistics.
- **Formulas.** XLSX is opened twice in lockstep: `data_only=True` for cached values and
  `data_only=False` to *count* formula cells. Formulas are never evaluated; formula cells with no
  stored result are reported as `uncached_formulas`.
- **Header detection.** Score = 0.20 fill + 0.15 overlap + 0.25 text + 0.10 unique + 0.05 short +
  0.15 consistency + 0.10 contrast (+0.06 first-row prior, title/low-text penalties) over the first
  60 rows, competing with a "no header" candidate. Confidence = best score minus a penalty when the
  runner-up is within 0.10; below 0.75 the UI asks for confirmation. A manual choice (`0` = none) is
  stored with `header_source = manual` and survives reprocessing.
- **Types.** Decided from values, never names. Excel text cells are never parsed; CSV text is parsed
  with conservative patterns (leading-zero strings stay text; day/month ambiguity is flagged, month-first
  assumed for storage). Incompatible kinds give `mixed` with a breakdown. `physical_type` and
  `semantic_type` (currency/percentage, also from number formats) are stored separately.
- **Profiling formulas** are documented in `profiling_service.py` (completeness, missing cells,
  duplicate rows excluding blank rows, null/unique percentages). Statistics are exact for the scanned
  rows; truncation sets `is_truncated` and a quality indicator.
- **Persistence** (migration `0003`): `worksheets`, `worksheet_columns`, `worksheet_profiles`,
  `column_profiles`, plus processing fields and wider status CHECK on `data_sources`. Analysis runs
  fully in memory and is then written in one transaction; a failed sheet keeps its previous derived
  data and is marked `failed`. Reprocessing upserts worksheets by name, preserving selection and
  manual header choices.
- **API.** `POST /data-sources/{id}/process` (synchronous; failures are reported in
  `data_source.status`, HTTP 200; 409 if already running), `GET /data-sources/{id}/worksheets`,
  `GET /worksheets/{id}`, `PATCH .../selection`, `GET .../preview` (page, page_size ≤ 200, search),
  `GET .../header-detection`, `PATCH .../header`, `GET .../profile`, `GET .../columns`,
  `GET .../columns/{cid}/profile`, `POST .../reprocess`. The stage is ready for background
  processing: only `WorksheetService.process` would move into a worker.
- **Preview** re-reads the stored file per request (streamed, no cache); search scans the file.
- **Known limitations.** Merged cells are not readable for `.xlsx` in read-only mode; `.xls` cannot
  tell formulas from values; Excel serial numbers without a date format stay numeric; whitespace-only
  CSV cells are text; search is a substring match over displayed values.

## Phase 3: BI Calculation Engine

- **Layers.** `routes (api/v1/calculations.py)` → `services (modules/bi_engine/services/*)` → `BIRepository`
  / `WorksheetRepository` → models. The calculators, expression parser, filter engine and aggregation
  operations are pure (no DB) and are tested without one. `DatasetLoader` is the only part that reads the
  stored file (via the Phase 2 readers and `infer_column`).
- **Dataset.** Loaded once per request (`max_process_rows + header` rows). If the row count differs from
  `worksheets.total_rows` the file changed and the API answers 409 ("reprocess"). Columns are materialised
  lazily as typed `Decimal`/`date` values; Excel error cells become empty and are counted. A zero-row
  "schema only" dataset validates definitions without reading the file. Warnings: truncated sheet,
  unconfirmed header, formulas without a stored result.
- **Roles.** Suggested from type + profile (numeric → measure, unless an integer with ≥ 95 % unique values
  over ≥ 20 rows, which looks like an identifier → dimension; text/boolean/date → dimension; `mixed` →
  restricted; `empty` → unusable). Overrides live in `field_role_overrides`. Percentage columns are loaded
  as percentage points (stored fraction × 100) and flagged.
- **Aggregations.** SUM/AVERAGE/MEDIAN need numeric fields; MIN/MAX accept numeric, date or time;
  COUNT DISTINCT / COUNT NON-EMPTY accept any usable type; COUNT counts records. Aggregates over zero values
  are null (no data), counts are 0. Group-by lists empty keys as their own group and returns at most
  `limit` groups (the total is reported and truncation flagged). The median of an even count is the mean of the two middle values.
- **Filters.** Operators by type — text: equals, not_equals, contains, not_contains, starts_with, ends_with,
  is_empty, is_not_empty (case-insensitive); numeric: equals, not_equals, gt, gte, lt, lte, between
  (inclusive), is_empty, is_not_empty; date: equals, before, after, between (calendar date); boolean:
  is_true, is_false, is_empty, is_not_empty; date and boolean also have is_empty/is_not_empty (date: equals, before, after, between). Null only satisfies `is_empty`. `applied filters` metadata is returned.
- **Expressions.** Grammar: `expr := term (('+'|'-') term)*`, `term := unary (('*'|'/') unary)*`,
  `unary := '-' unary | primary`, `primary := number | '[' name ']' | '(' expr ')'`. Limits: 1000 chars,
  200 nodes, depth 40. A reference is a numeric column or another measure; ambiguity is an error. Measure
  names are unique per worksheet and may not equal a column name. Delete/rename is blocked while other
  measures or KPIs depend on it.
- **KPIs.** `aggregation`, `ratio` (numerator/denominator aggregations × multiplier) and `comparison`
  (aggregation over an explicit period vs. previous period or year-over-year, with a chosen metric). Stored as
  JSON `configuration`; `issues` lists problems when the underlying columns changed.
- **Dates.** Grains: year, quarter, month, week (ISO, Monday start), day, month_name, year_month. Period
  text: `2024`, `2024-Q3`, `2024-09`, `2024-W37`, `2024-09-15`, or `latest_in_data`. YoY only for
  month/quarter/year. Percentage change = (current − previous) / |previous| × 100; previous = 0 →
  `undefined`; an empty period → `no_data`. The latest period is flagged incomplete when it does not reach
  its end, as is a previous period that starts before the data. Gaps are never filled.
- **Precision.** `Decimal` context: 28 digits, ROUND_HALF_UP; floats convert through `repr`. Reported
  values round to 6 dp; display uses 2 dp (counts 0).
- **Traceability.** `Trace` = engine version, calculation time, worksheet and file, formula text, source
  fields, filters, rounding note. Results are never persisted, so `CalculationRun` was deliberately not
  added; the stored file plus definitions reproduce any result.
- **Persistence** (migration `0004`): `measure_definitions`, `kpi_definitions`, `field_role_overrides`.
  Worksheet reprocessing now keeps column ids stable (updated by position), so definitions survive it.
- **API.** `GET /worksheets/{id}/fields`, `PATCH .../fields/{cid}/role`; measures: `GET|POST
  /worksheets/{id}/measures` (paginated, page_size ≤ 100), `POST .../measures/validate|preview`, `GET|PUT|
  DELETE /measures/{id}`, `POST /measures/{id}/preview`; `POST /worksheets/{id}/aggregate`,
  `/date-groups`, `/period-comparison`; KPIs: `GET /kpi-templates`, `GET|POST /worksheets/{id}/kpis`,
  `POST .../kpis/preview`, `GET|PUT|DELETE /kpis/{id}`, `POST /kpis/{id}/calculate`. Timeouts → 504.
- **Limitations.** Expressions are row-level (aggregate-level ratios are ratio KPIs); a ratio KPI divides two
  aggregates that may cover different rows (e.g. Cost empty on some rows) — the per-aggregate counts show
  this but no warning is raised; measures are filterable through the API but the UI filters on columns
  and measures equally; month-name groups combine years; the engine inherits Phase 2 limits (200,000 rows,
  merged cells, `.xls` formulas); each request re-reads the file (no caching).

## Phase 4: Dashboard Generation Engine

- **Layers.** `routes (api/v1/dashboards.py)` → `services (modules/dashboard_engine/services/*)` →
  `DashboardRepository` → models `Dashboard` → `DashboardPage` → `DashboardWidget` (migration `0005`;
  cascade from project/dashboard/page; `source_worksheet_id` is `SET NULL` so a deleted worksheet leaves the widget
  reporting "unavailable"). Pure parts: `recommendations/engine.py`, `layouts/engine.py`, `schemas/config.py`.
- **Definition vs. presentation.** `source_definition` (what to calculate: a saved KPI, an aggregation of up to
  four measures with one dimension/date grain/filters, or a records column list) is separate from `configuration`
  (legend, labels, tooltip, smoothing, axis titles, table page size). Both are `extra="forbid"` Pydantic models;
  nothing executable is accepted. `WidgetValidator` checks each definition against the real worksheet (ownership by
  project, field existence, numeric measures, date grain rules, KPI validity) and returns 422 `invalid_widget`.
- **Values.** `DashboardQueryService` calls the Phase 3 `run_aggregation` / `calculate_kpi` with one `BIContext`
  per request, so a worksheet is read once for all its widgets. It only aligns series by category, builds payloads and
  paginates/sorts summary tables. Results are never stored; `dashboards.last_refreshed_at` is.
- **Recommendations.** Thresholds: ≤ 8 categories are "small", pie/donut ≤ 12, vertical bars ≤ 12, horizontal ≤ 30.
  Default date grain: span ≤ 45 days → day, ≤ 3 years → month, else year.
- **Layout.** 12 columns, presets *standard* and *compact*; KPIs share a strip, charts start on a new row, placement
  is left to right with wrapping, deterministic and overlap-free (`has_overlap` is enforced on save). Positions are stored
  per widget (Phase 5 adds drag/resize on top of this).
- **Generation.** `plan` (preview, stores nothing) and `generate` (stores) share one planner: each selected dimension ×
  up to 3 measures; date dimensions → line; categorical → the recommender's bar; a donut for the first categorical
  dimension with 2–8 categories; a scatter when ≥ 2 measures; at most 12 charts; page 1 "Overview" = KPIs + 4 charts,
  further charts on "Analysis N" pages of 6. The wizard sends the accepted charts explicitly, with the same sort
  order and limits the preview used.
- **Filters.** `DashboardFilter {worksheet_id, field, value, source_widget_id}`. 422 `incompatible_filter` if no widget
  reads that worksheet, it belongs to another project, the field is not a column, or the field is a date. Widgets on other
  worksheets are returned with `dashboard_filter.applied = false` and a reason; the source widget is not filtered.
- **Refresh.** `POST /dashboards/{id}/refresh` = results with `refresh=True`; `last_refreshed_at` is set only for an
  unfiltered whole-dashboard run in which no widget failed.
- **API.** `GET|POST /dashboards` (paginated, `page_size ≤ 100`; `q`, `status`, `project_id`), `GET|PUT|DELETE
  /dashboards/{id}`, `/configuration`, `POST /dashboards/recommendations|plan|widget-preview|generate`,
  `POST /dashboards/{id}/results|refresh`, pages (`/dashboards/{id}/pages`, `PUT .../pages/order`,
  `PUT|DELETE /dashboard-pages/{id}`), widgets (`/dashboard-pages/{id}/widgets`, `GET|PUT|DELETE
  /dashboard-widgets/{id}`, `POST .../results|refresh`, `GET .../trace`). Deleting the last page is 409.
- **Frontend.** `features/dashboards/`: `chart-options.ts` (pure: server payload → ECharts option; values stay strings
  from the server, tooltips use the server's display strings), `echart.tsx` (SVG renderer, ResizeObserver, theme from CSS
  tokens `--chart-1…6`), widgets, grid, page tabs, details panel, wizard, gallery. ECharts is code-split with the viewer and
  wizard routes.
- **Limitations.** No UI to add or edit a single widget (the API supports it); click-filter works on categorical
  bar/pie/donut charts only and applies to the whole dashboard; the details panel shows the unfiltered calculation;
  a pie slice without a value is omitted; summary tables are limited by the widget's `limit`; every request re-reads
  the stored file (Phase 3 behaviour); the ratio-KPI note from Phase 3 still applies; the Phase 1 shell has no mobile
  navigation drawer, so at phone width the sidebar must be collapsed.

## Phase 5: Interactive Dashboard Builder

- **Backend.** Migration `0006` adds `dashboard_filters` (scope `dashboard|page|widget` with CHECK constraints,
  worksheet `SET NULL`). New services: `DashboardBuilderService` (document save, layout, filter CRUD, validate, publish),
  `FilterOptionsService` (bounded distinct values or min/max), and `ResultsService.evaluate`. `filters.py` turns runtime
  `FilterSelection`s (saved filter values and cross-filter clicks) into Phase 3 `FilterCondition`/`FilterGroup`s, so filtering
  is always done by the BI engine. Number formatting (`NumberFormat`) is applied server-side.
- **Evaluate, not saved results.** `POST /dashboards/evaluate` calculates an arbitrary set of widgets (the editor's unsaved
  draft) with selections and drill state. It is stateless and project-guarded; the viewer uses it for everything, so view,
  edit and preview show the same numbers. Selections are applied only to widgets on the same worksheet; the response lists
  each filter as applied or not (with the reason). The source widget of a cross-filter is not filtered by it.
- **Document save.** `PUT /dashboards/{id}/document` replaces pages, widgets and filters in one transaction, guarded by
  `base_version` (409 `version_conflict`). Widgets whose semantics did not change are not re-validated (so a widget whose KPI
  was deleted can still be saved); changed widgets are fully validated (422). Foreign ids are rejected.
- **Publish.** `validate` returns issues (e.g. `missing_kpi`); `publish` refuses with 422 `dashboard_invalid` and the issue list.
  Published dashboards stay editable and saves apply immediately (no draft/published copies).
- **Drill-down.** `AggregationSource.drill_path` (max 3 further categorical columns). Runtime `DrillState` selects the
  level and filters by the clicked values; no hierarchy is ever inferred.
- **Frontend.** `features/dashboards/builder/`: pure reducer with history (`editor-state.ts`, 50 steps, configuration only),
  separate runtime `interaction.ts` (filter values, cross selections, drills: never saved, never in undo), `use-dashboard-editor.ts`
  (single-flight save with `base_version`, unsaved guard), `dashboard-canvas.tsx` (React Grid Layout; desktop ≥ 1024px drag/resize,
  tablet 6-column display, mobile single column; only the desktop layout is saved), config panels, filter bar/manager, toolbar.
- **Unsaved-changes protection (what a browser can and cannot do).** While the draft is dirty: an in-app link click and browser
  Back/Forward ask with `window.confirm` (Cancel keeps the draft; OK leaves and discards it, nothing is saved). The Back/Forward
  guard lives in `lib/history-guard.ts`, registered at app start so it runs before React Router's own `popstate` listener (a guard
  registered by the editor would be unmounted by the router before it could ask). Reload and tab close can only *request* the
  browser's own `beforeunload` prompt: browsers show it only after user interaction, ignore custom text and may suppress it, so it
  is a best-effort warning, never a guarantee. Dialogs from `confirm` can also be suppressed by a browser.
- **Limitations.** No autosave; a published dashboard is changed live by Save; no drill-through to records; "percent" number format
  appends % without multiplying; drag/resize is desktop-only (tablet/mobile are arrangements of the same layout); every
  evaluate re-reads the stored file for its worksheets (no cross-request cache); undo does not cover filter values or drills.

## Phase 6: AI (foundation, 6A generation, 6B chat/insights, 6C editing)

Milestones 6A–6C (generation, conversational BI, insights, conversational editing, validation and evaluation) are
described in [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md). The rest of this section covers the foundation (milestone 1).

### Foundation

Scope: a reliable base for the AI features (generation, chat, insights and editing now build on it).

**Layout** (`backend/app/ai`): `base.py` (provider interface: name, model, `configured`, `generate_text`,
`generate_json`), `providers/deepseek.py` (OpenAI-compatible `POST {AI_BASE_URL}/chat/completions` over `httpx`),
`registry.py` (picks the provider; `gemini/openai/anthropic/ollama` are listed as *planned*, not implemented),
`exceptions.py` (normalised errors with fixed messages), `pricing.py`, `services/cost_service.py`,
`services/usage_service.py`, `services/ai_service.py`, `context.py`, `schemas.py`. Persistence follows the usual
route → service → repository → model (`AIUsage`, table `ai_usage`, migration `0007`).

**Request path** (`AIService`): enabled → provider implemented → key configured → clamp output tokens →
request-size check (estimated input + output ≤ `AI_MAX_REQUEST_TOKENS`) → daily limit → price known → monthly
budget (recorded spend + in-flight reservations + worst-case cost of this request) → provider call → one usage row.
A refused request is recorded as `blocked`, is not counted as sent and costs nothing. Transient failures (rate
limit, 5xx, timeout, network, empty or invalid JSON, schema mismatch) are retried up to `AI_MAX_RETRIES` (default
1) with a short back-off; each attempt re-runs the checks and has its own row. The connection test never retries.

**Provider errors** are normalised (auth, insufficient balance, invalid request, rate limit, provider, timeout,
network, content filtered, empty, truncated, invalid JSON, validation) and carry any token usage the provider did
report, so spent tokens are recorded even when the answer is unusable.

**Cost**: tokens × a versioned rate table (cache hit / cache miss / output, peak and off-peak). Each estimate stores
a snapshot of the rates used. Unknown usage or an unpriced model yields `NULL`, never 0. Estimates are not
invoices. Limits are best-effort: per-process reservation ledger, UTC periods, no holiday calendar.

**API** (`/api/v1/ai`): `GET /status`, `POST /test-connection`, `GET /usage?period=month|today|all`,
`GET /usage/history?page&page_size&status`. Schemas contain no secret field (only `api_key_configured`).

**Privacy**: `context.py` builds schema-only worksheet context from the Phase 3 field catalog (ids, names, types,
roles, aggregation availability, counts; counts withheld for possibly-personal column names). No rows, values,
file names or notes; names are not anonymised. The 6A–6C services build on it (`workbook_context.py`).

**Frontend**: `features/ai` (types, TanStack Query hooks, `AISettingsSection`) rendered in Settings. The test
button is the only thing that triggers a provider request.

**Limitations**: only DeepSeek is implemented; no streaming; no multi-process budget accounting; prices are
a snapshot (`PRICING_VERSION`) that must be updated by hand; the live API has not been exercised unless the
optional live test is run with a real key.



## Phase 7: exports, accounts and sharing
- `app/exports/` (data builder → renderers: `pdf`, `image`, `pptx_export`, `xlsx_export`, `csv_export`; `service` runs a
  render on a bounded worker pool with timeout, stores the file via `StorageService`, writes an `exports` row with TTL).
  Details: [EXPORTS.md](EXPORTS.md).
- Auth/sharing: `models/user.py`, `models/sharing.py`; `services/{auth,access,sharing,public}_service.py`;
  `api/guard.py` (central deny-by-default role guard); `api/v1/{auth,sharing,public,exports}.py`. Details:
  [SHARING_AND_SECURITY.md](SHARING_AND_SECURITY.md).
- Frontend: `features/auth` (gate + login), `features/sharing` (dialog, public viewer), `features/exports` (dialog).
  Public viewer calls use `publicClient` (no cookie).
