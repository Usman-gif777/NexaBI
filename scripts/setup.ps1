# Installs backend (Python venv) and frontend (npm) dependencies. No admin rights needed.
. "$PSScriptRoot\_common.ps1"

Write-Host '==> Creating backend virtual environment'
if (-not (Test-Path $VenvPython)) {
    python -m venv (Join-Path $Backend '.venv')
}
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $Backend 'requirements.txt')

Write-Host '==> Installing frontend dependencies'
Push-Location $Web
try { npm install } finally { Pop-Location }

Write-Host '==> Applying database migrations'
Push-Location $Backend
try { & $VenvPython -m alembic upgrade head } finally { Pop-Location }

Write-Host 'Setup complete. Start the app with scripts\dev-backend.ps1 and scripts\dev-frontend.ps1.'
