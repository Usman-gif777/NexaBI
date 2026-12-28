# Shared helpers for NexaBI PowerShell scripts.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Web = Join-Path $Root 'apps\web'
$VenvPython = Join-Path $Backend '.venv\Scripts\python.exe'

function Assert-Venv {
    if (-not (Test-Path $VenvPython)) {
        throw "Backend virtual environment not found. Run scripts\setup.ps1 first."
    }
}
