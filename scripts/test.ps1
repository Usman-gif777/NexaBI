# Runs backend (pytest) and frontend (vitest) tests.
. "$PSScriptRoot\_common.ps1"
Assert-Venv
Push-Location $Backend
try { & $VenvPython -m pytest } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Push-Location $Web
try { npm test } finally { Pop-Location }
