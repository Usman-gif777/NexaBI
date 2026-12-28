NexaBI 0.9.0 - portable Windows/Linux bundle
=============================================

WHAT THIS IS
  The complete NexaBI application (backend + web interface) that runs on your own computer. It opens in your
  web browser, talks only to 127.0.0.1 (this computer), and needs no administrator rights.
  This is NOT the Tauri .exe installer: that has to be built on a Windows PC (see "Windows installer" below).

REQUIREMENTS
  Python 3.11 or newer (3.13 recommended) from https://www.python.org/downloads/ - tick "Add python.exe to PATH".
  Internet connection on the FIRST start only (installs the components into a private folder).

START
  1. Unzip this folder anywhere (for example C:\NexaBI).
  2. Double-click Start-NexaBI.bat  (Linux/macOS: python3 nexabi_launcher.py)
  3. Wait for the black window to say "NexaBI is running". Your browser opens by itself.
  4. Create your account on the first screen (the first account is the administrator).
  Keep the black window open while you work. Close it (or press Ctrl+C) to stop NexaBI.

YOUR DATA
  Windows: %LOCALAPPDATA%\NexaBI\data   (database, uploaded workbooks, logs)
  Linux:   ~/.local/share/NexaBI/data
  Updating = unzip a newer bundle somewhere and start it; your data stays. To remove everything, delete that
  folder (and %LOCALAPPDATA%\NexaBI\venv). Back up by copying the data folder while NexaBI is closed.

AI (optional)
  Everything works without it. To enable AI, create %LOCALAPPDATA%\NexaBI\data\config.env containing
      AI_ENABLED=true
      DEEPSEEK_API_KEY=<your key>
  then restart. Never share that key.

WINDOWS INSTALLER (.exe)
  Needs a Windows PC with Rust, Node and Python. Run Build-Installer.ps1 from the source/ folder. Details: docs\DESKTOP.md.

TROUBLESHOOTING
  "Python not found"        -> install Python, tick Add to PATH, run again.
  "already running"         -> close the other NexaBI window.
  Browser shows "forbidden" -> open NexaBI only through Start-NexaBI.bat (the link contains a one-time secret).
  Anything else             -> see the log: <data folder>\logs\backend.log
