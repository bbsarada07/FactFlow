# One-command setup on Windows (PowerShell):  .\setup.ps1          install everything
#                                             .\setup.ps1 -Test    install, then run every test suite
#                                             .\setup.ps1 -Run     install, then start backend and frontend
# Needs Python 3.11 (py launcher) and Node 20+. Never overwrites backend/.env or frontend/.env.local.
param([switch]$Test, [switch]$Run)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

Write-Host "== Backend: virtual environment and packages"
Push-Location "$root\backend"
if (-not (Test-Path venv)) { py -3.11 -m venv venv }
venv\Scripts\python -m pip install --quiet --upgrade pip
venv\Scripts\python -m pip install --quiet -r requirements.txt -r requirements-dev.txt
Pop-Location

Write-Host "== Environment files"
& "$root\backend\venv\Scripts\python" "$root\scripts\init_env.py"

Write-Host "== Frontend: packages"
Push-Location "$root\frontend"
npm install --no-fund --no-audit
Pop-Location

if ($Test) {
    Write-Host "== Tests"
    Push-Location "$root\backend"; venv\Scripts\python -m pytest -q; $b = $LASTEXITCODE; Pop-Location
    Push-Location "$root\frontend"; npm run lint; npm test; npm run check:strings; $f = $LASTEXITCODE; Pop-Location
    if ($b -ne 0 -or $f -ne 0) { Write-Host "Some tests failed"; exit 1 }
}
if ($Run) {
    Start-Process -WorkingDirectory "$root\backend" -FilePath "$root\backend\venv\Scripts\python" -ArgumentList "-m uvicorn main:app --port 8000"
    Push-Location "$root\frontend"; npm run dev; Pop-Location
}
Write-Host "Done. Backend: cd backend; venv\Scripts\python -m uvicorn main:app --port 8000   Frontend: cd frontend; npm run dev"
