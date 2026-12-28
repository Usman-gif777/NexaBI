# Development Roadmap

Only the phases below are named in the Phase 0 brief. Phases marked *(proposed)* are placeholders
to be confirmed before work starts.

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Application foundation: shell, Projects CRUD, SQLite/Alembic, theming, docs | Done |
| 1 | Project workspace and data-source management: uploads, storage, NexaBI branding | Done |
| 2 | Excel Data Engine: worksheet parsing, header/type detection, preview, profiling | Done (approved) |
| 3 | BI calculation engine: field catalog, aggregations, filters, calculated measures, KPIs, date comparisons | Done (approved) |
| 4 | Dashboard generation engine: wizard, deterministic chart recommendations, ECharts viewer, multi-page dashboards, refresh, same-worksheet click filter | Done (approved) |
| 5 | Interactive dashboard builder: edit mode, widget configuration, drag/resize, filters, cross-filtering, drill-down, pages, undo/redo, save, publish | Done (approved) |
| 6 | AI: foundation (DeepSeek provider, usage/cost controls, Settings UI), 6A dashboard generation, 6B conversational BI + insights, 6C conversational dashboard editing, validation and evaluation | Implemented (awaiting approval) |
| 7 | Exports (PDF, PNG, PPTX, XLSX, CSV), minimal accounts, internal sharing (Viewer/Editor), public read-only links, audit | Implemented (awaiting approval) |
| 7.1 | Security review: first-account ownership, search/AI privacy, registration modes, secure cookies | Done |
| 8 | Windows desktop application (Tauri 2): sidecar backend, native save dialog, NSIS per-user installer config | Implemented; Windows build/installer **not tested** (no Windows machine) |
| 9 | Enterprise: password change/reset, admin area, audit trail, PostgreSQL, Docker/Caddy deployment, backup/restore, health/metrics | Implemented; organizations/SSO/MFA **deferred**; Docker images not built here |

Each phase is approved before the next begins.
