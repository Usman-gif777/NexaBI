# Starts the Vite dev server on http://localhost:5173.
. "$PSScriptRoot\_common.ps1"
Push-Location $Web
try { npm run dev } finally { Pop-Location }
