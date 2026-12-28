"""Build the desktop backend executable and place it where Tauri expects it.

    python scripts/build_sidecar.py            # from the repo root, inside the backend virtualenv

Tauri requires sidecars to be named `<name>-<target-triple>[.exe]`. PyInstaller cannot cross-compile: build the Windows
sidecar ON Windows (see docs/DESKTOP_RELEASE.md). The same script builds a Linux/macOS binary on those systems.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
OUT = ROOT / "src-tauri" / "binaries"


def host_triple() -> str:
    out = subprocess.run(["rustc", "-vV"], capture_output=True, text=True, check=True).stdout
    return next(line.split(":", 1)[1].strip() for line in out.splitlines() if line.startswith("host:"))


def main() -> int:
    triple = host_triple()
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", str(BACKEND / "dist"),
         "--workpath", str(BACKEND / "build"), str(BACKEND / "nexabi-backend.spec")],
        cwd=BACKEND, check=True,
    )
    exe = BACKEND / "dist" / ("nexabi-backend.exe" if triple.endswith("windows-msvc") else "nexabi-backend")
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / (f"nexabi-backend-{triple}" + (".exe" if exe.suffix == ".exe" else ""))
    shutil.copy2(exe, target)
    print(f"Sidecar: {target} ({target.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
