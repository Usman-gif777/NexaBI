# Starts the FastAPI backend on http://localhost:8000 (migrations run automatically on startup).
. "$PSScriptRoot\_common.ps1"
Assert-Venv
Push-Location $Backend
try { & $VenvPython -m uvicorn app.main:app --reload --port 8000 } finally { Pop-Location }
