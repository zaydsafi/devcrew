# One command to start DevCrew on Windows.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
if (-not (Test-Path ".venv")) { Write-Error "Run scripts\install.ps1 first"; exit 1 }
if (-not (Test-Path "frontend\dist\index.html")) { Push-Location frontend; npm run build; Pop-Location }
$HostAddr = if ($env:DEVCREW_HOST) { $env:DEVCREW_HOST } else { "127.0.0.1" }
$Port = if ($env:DEVCREW_PORT) { $env:DEVCREW_PORT } else { "8000" }
Write-Host "DevCrew: http://${HostAddr}:${Port}  (API docs at /docs)"
& ".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host $HostAddr --port $Port
