# One command to install DevCrew on Windows.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

foreach ($tool in @("python", "node", "npm")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { Write-Error "$tool is required"; exit 1 }
}

Write-Host "==> Python environment"
if (-not (Test-Path ".venv")) { python -m venv .venv }
& ".venv\Scripts\python.exe" -m pip install --upgrade pip | Out-Null
& ".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt

Write-Host "==> Headless browser (browser tool)"
& ".venv\Scripts\python.exe" -m playwright install chromium
if ($LASTEXITCODE -ne 0) { Write-Host "Warning: Chromium did not install. Run .venv\Scripts\python -m playwright install chromium later." }

Write-Host "==> Frontend"
Push-Location frontend
npm install --no-audit --no-fund
npm run build
Pop-Location

Write-Host ""
Write-Host "Install done. Start DevCrew with: powershell -ExecutionPolicy Bypass -File scripts\start.ps1"
