# Windows desktop app (Phase 8)

## Architecture
```
Tauri shell (Rust, src-tauri/)  ──spawns──►  nexabi-backend(.exe)  (PyInstaller-bundled FastAPI, 127.0.0.1 only)
        │                                         │ serves the built React app + /api  (same origin: cookies just work)
        └── window ──► http://127.0.0.1:<free port>/__launch?secret=<random per launch>
```
* **Why a sidecar:** the BI engine, Excel ingestion and exports are Python; rewriting them would duplicate logic. The
  backend is frozen with PyInstaller so the user needs no Python or Node. (`backend/nexabi-backend.spec`, `scripts/build_sidecar.py`)
* **Why the backend serves the frontend:** the window and API share one origin, so the web app's session cookie, origin
  check and CORS rules apply unchanged. No second frontend, no duplicated logic.
* **Local-process protection:** the backend binds `127.0.0.1` on a free port and refuses every request that lacks the
  random launch secret (header) or the cookie `/__launch?secret=` hands out; the Host header must be loopback (DNS-rebinding
  defence). The secret lives only in memory/environment of the two processes, is never written to disk or logged, and the
  access log is off (`backend/app/desktop.py`).
* **Startup:** Tauri picks the data folder, spawns the sidecar, waits for `NEXABI_READY`, polls `/api/v1/health/ready`
  (database + storage), then navigates the window. Failures show an error page with the sidecar's last stderr lines and a
  "Try again" button (exit code 3 = already running for this account).
* **Shutdown:** on exit Tauri calls `POST /__shutdown` (graceful, SQLite closes), waits 5 s, then force-kills.
* **One backend per data folder:** an OS file lock (`backend.lock`) plus Tauri's single-instance plugin.

## Where data lives
`%LOCALAPPDATA%\com.nexabi.desktop\` : `nexabi.db`, `uploads\`, `backups\`, `logs\backend.log` (rotating), `tmp\`, optional
`config.env` (e.g. `AI_ENABLED=true`, `DEEPSEEK_API_KEY=...`; you create it yourself). Nothing is stored in the install
folder, so upgrades and uninstalls never touch it. The NSIS installer is **per-user** (no administrator rights) and the
uninstaller does not offer to delete this folder: remove it manually if you want your data gone.

## Native integration
Window min size 1024×680; native **Save as** dialog for all five export formats (`src/lib/desktop.ts`, safe Windows file
names); file upload uses the system file picker of the web view; Settings → *Desktop app* shows version, engine state and
folders. Without a network everything except AI works; AI says it is unavailable rather than pretending.
Keyboard shortcuts and desktop notifications: the notification plugin is registered but **no feature uses it yet**.

## Build (on Windows)
Prerequisites: Rust (MSVC toolchain), Node 22, Python 3.13 with `backend/requirements.txt` + `pyinstaller`, WebView2
(Windows 11 has it; the installer downloads the bootstrapper otherwise, which needs internet once).
```
cd apps/web && npm ci && npm run build          # frontend  -> apps/web/dist (bundled as resources/web)
cd .. && python scripts\build_sidecar.py         # backend   -> src-tauri\binaries\nexabi-backend-x86_64-pc-windows-msvc.exe
cd src-tauri && cargo install tauri-cli --version "^2" && cargo tauri build     # -> src-tauri\target\release\bundle\nsis\NexaBI_<version>_x64-setup.exe
```
A portable build is not produced (the per-user installer is the supported route).

## Updates
Not implemented. Tauri's updater needs a signing key and an HTTPS release feed, neither of which exists yet, and unsigned
updates must never be installed silently. To release a new version, bump versions, build, sign, and ship a new installer;
installing over the old version keeps the data folder (the backend applies Alembic migrations at start).
Code signing (Authenticode) is also not configured: Windows SmartScreen will warn on an unsigned installer.

## Troubleshooting
| Symptom | What to do |
|---|---|
| "could not start" + exit code 3 | NexaBI is already running (check Task Manager for `nexabi-backend`). |
| "did not become healthy" | Open `%LOCALAPPDATA%\com.nexabi.desktop\logs\backend.log`; look for migration or disk-space errors. |
| Blank window | WebView2 missing: install the Evergreen runtime from Microsoft. |
| Antivirus quarantines the backend | The PyInstaller executable is unsigned; allow-list it or sign it. |
| AI unavailable | Expected without internet or without `config.env`; everything else works. |

## What was tested, and where
See the final report. **Not tested on Windows:** the installer, WebView2 behaviour, upgrade/uninstall, native dialogs. What was
tested on Linux: the sidecar entry point, launch-secret gate, graceful shutdown, data-folder layout, single-instance lock
(`tests/test_phase8_desktop.py`), a real PyInstaller-frozen sidecar run, `cargo check` of the Rust shell, and the frontend bridge (Vitest).
