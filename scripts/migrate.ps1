# Applies database migrations (alembic upgrade head). Pass extra alembic args to override.
. "$PSScriptRoot\_common.ps1"
Assert-Venv
Push-Location $Backend
try {
    if ($args.Count -gt 0) { & $VenvPython -m alembic @args } else { & $VenvPython -m alembic upgrade head }
} finally { Pop-Location }
