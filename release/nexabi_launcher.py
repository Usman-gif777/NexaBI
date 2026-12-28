"""NexaBI launcher (portable bundle). Standard library only; run it with any Python 3.11+.

First run creates a private virtual environment and installs the dependencies (needs internet once). After that it starts the
local backend on 127.0.0.1 with a random launch secret and opens your browser. Closing this window stops NexaBI.
Your data lives in a user folder (see README-INSTALL.txt), never inside this bundle, so replacing the bundle keeps it.
"""

import hashlib
import os
import secrets
import signal
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_NAME = "NexaBI"


def home() -> Path:
    override = os.environ.get("NEXABI_HOME")
    if override:
        return Path(override)
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_NAME
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_NAME


def venv_python(env: Path) -> Path:
    return env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def ensure_environment(base: Path) -> Path:
    req = HERE / "backend" / "requirements.txt"
    stamp = hashlib.sha256(req.read_bytes()).hexdigest()
    env = base / "venv"
    marker = env / ".nexabi-requirements"
    py = venv_python(env)
    if py.exists() and marker.exists() and marker.read_text() == stamp:
        return py
    print("First start: installing NexaBI's components (one time, a few minutes, needs internet)...", flush=True)
    venv.EnvBuilder(with_pip=True, clear=env.exists()).create(env)
    subprocess.run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(req)], check=True)
    marker.write_text(stamp)
    return py


def _stop(*_: object) -> None:
    raise KeyboardInterrupt  # unwinds to the clean-shutdown block in main()


def main(argv: list[str]) -> int:
    if sys.version_info < (3, 11):
        print("NexaBI needs Python 3.11 or newer (3.13 recommended). Install it from python.org and run this again.")
        return 2
    no_browser = "--no-browser" in argv
    base = home()
    base.mkdir(parents=True, exist_ok=True)
    try:
        py = ensure_environment(base)
    except subprocess.CalledProcessError:
        print("Installing the components failed. Check your internet connection and run this again.")
        return 2
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):  # closing the window / killing the launcher must stop the backend too
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _stop)
    launch_secret = secrets.token_hex(32)
    env = {**os.environ, "NEXABI_LAUNCH_SECRET": launch_secret}
    proc = subprocess.Popen(
        [str(py), str(HERE / "backend" / "desktop_main.py"), "--data-dir", str(base / "data"),
         "--static-dir", str(HERE / "web")],
        cwd=HERE / "backend", env=env, stdout=subprocess.PIPE, text=True, bufsize=1,
    )
    port = None
    deadline = time.time() + 90
    assert proc.stdout is not None
    while time.time() < deadline and port is None:
        line = proc.stdout.readline()
        if line.startswith("NEXABI_READY port="):
            port = int(line.split("=", 1)[1])
        elif not line and proc.poll() is not None:
            break
    if port is None:
        code = proc.poll()
        if code == 3:
            print("NexaBI is already running for this user (close the other window first).")
        else:
            print(f"NexaBI could not start. Details are in {base / 'data' / 'logs' / 'backend.log'}")
        proc.kill()
        return 1
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/v1/health/ready", headers={"X-NexaBI-Launch-Secret": launch_secret}
    )
    try:
        urllib.request.urlopen(request, timeout=10).read()
    except Exception:
        print("NexaBI started but its database/storage check failed. See the log folder:", base / "data" / "logs")
        proc.kill()
        return 1
    url = f"http://127.0.0.1:{port}/__launch?secret={launch_secret}"
    print(f"NexaBI is running at http://127.0.0.1:{port}/  (data: {base / 'data'})")
    print("Keep this window open while you use NexaBI. Close it or press Ctrl+C to stop.", flush=True)
    if no_browser:
        print(f"LAUNCH_URL={url}", flush=True)
    else:
        webbrowser.open(url)
    try:
        # keep draining output so the child never blocks on a full pipe
        for _ in proc.stdout:
            pass
        proc.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if proc.poll() is None:
            try:
                urllib.request.urlopen(
                    urllib.request.Request(f"http://127.0.0.1:{port}/__shutdown", method="POST",
                                           headers={"X-NexaBI-Launch-Secret": launch_secret}), timeout=5)
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
