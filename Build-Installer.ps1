# Builds the real Windows installer (NSIS, per-user) on a Windows machine. See docs/DESKTOP.md.
# Prerequisites: Rust (MSVC), Node 22, Python 3.13 + backend requirements + pyinstaller.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$root\apps\web")) { $root = $PSScriptRoot }   # works from the repo or from this bundle's source/ folder
Push-Location "$root\apps\web"; npm ci; npm run build; Pop-Location
python "$root\scripts\build_sidecar.py"
Push-Location "$root\src-tauri"; cargo install tauri-cli --version "^2" --locked; cargo tauri build; Pop-Location
Get-ChildItem "$root\src-tauri\target\release\bundle\nsis\*.exe"
