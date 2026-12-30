<p align="center"><img src="apps/web/public/logo.png" alt="NexaBI - Turn Data Into Decisions." width="420"></p>

# NexaBI

Turn Excel workbooks into dashboards: upload, define KPIs, build or start from a template, share and export.
FastAPI + React, SQLite for one person or PostgreSQL for a team. Desktop shell (Tauri) in `src-tauri/`.

* **Use it:** read [`docs/USER_MANUAL.md`](docs/USER_MANUAL.md) (also `docs/NexaBI-User-Manual.pdf` / `.docx`).
* **Run the portable bundle:** `release/README-INSTALL.txt`.
* **Develop:** `cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest && .venv/bin/pytest -q`;
  `cd apps/web && npm ci && npm run dev`.
* **Deploy / desktop:** `docs/ENTERPRISE_DEPLOYMENT.md`, `docs/DESKTOP.md`.

Status and limits: see chapter 16 of the user manual. Dashboard templates live in
`backend/app/modules/dashboard_engine/templates/`.
# NexaBI
