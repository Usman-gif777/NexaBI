"""Assemble the portable release bundle:  python scripts/package_release.py  ->  dist/NexaBI-<version>-portable.zip
Run `npm run build` in apps/web first. Contains the backend (no tests, no secrets, no databases), the built web app,
the launcher and the installer build script + sources needed to build the Tauri installer on Windows."""

import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
version = re.search(r'app_version: str = "([^"]+)"', (ROOT / "backend/app/core/config.py").read_text()).group(1)
dist = ROOT / "dist"
stage = dist / f"NexaBI-{version}"
shutil.rmtree(stage, ignore_errors=True)
stage.mkdir(parents=True)
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", ".venv", "tests", "tests_live", "build", "dist", "*.db", ".env",
                              ".pytest_cache", ".ruff_cache", "target", "node_modules", "gen")
_base = SKIP


def SKIP(directory, names):  # noqa: N802 - runtime data (backend/storage) is excluded, the app.storage PACKAGE is not
    skipped = set(_base(directory, names))
    if Path(directory).name == "backend" and "storage" in names:
        skipped.add("storage")
    if Path(directory).name == "src-tauri" and "binaries" in names:
        skipped.add("binaries")  # built per platform (Build-Installer.ps1); a Linux sidecar is useless on Windows and ~100 MB
    return skipped

if not (ROOT / "apps/web/dist/index.html").is_file():
    sys.exit("Build the frontend first: cd apps/web && npm run build")
bk = stage / "backend"
shutil.copytree(ROOT / "backend/app", bk / "app", ignore=SKIP)
shutil.copytree(ROOT / "backend/migrations", bk / "migrations", ignore=SKIP)
for f in ("alembic.ini", "requirements.txt", "desktop_main.py"):
    shutil.copy2(ROOT / "backend" / f, bk / f)
shutil.copytree(ROOT / "apps/web/dist", stage / "web")
for f in ("nexabi_launcher.py", "Start-NexaBI.bat", "README-INSTALL.txt", "Build-Installer.ps1"):
    shutil.copy2(ROOT / "release" / f, stage / f)
for f in ("NexaBI-User-Manual.pdf", "NexaBI-User-Manual.docx"):
    shutil.copy2(ROOT / "docs" / f, stage / f)
src = stage / "source"   # what the Windows installer build needs
shutil.copytree(ROOT / "src-tauri", src / "src-tauri", ignore=SKIP)
shutil.copytree(ROOT / "scripts", src / "scripts", ignore=SKIP)
shutil.copytree(ROOT / "docs", src / "docs")
shutil.copytree(ROOT / "backend", src / "backend", ignore=SKIP)
shutil.copytree(ROOT / "apps/web", src / "apps" / "web", ignore=SKIP)
shutil.copy2(ROOT / "release" / "Build-Installer.ps1", src / "Build-Installer.ps1")
out = dist / f"NexaBI-{version}-portable.zip"
out.unlink(missing_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            z.write(p, p.relative_to(stage.parent))
print(out, f"{out.stat().st_size / 1e6:.1f} MB")
