# Build a standalone Windows folder and ZIP for DevCrew.
# It carries its own Python, the backend and the built interface, so it runs
# offline on Windows with no install and no administrator rights.
#
# Usage (PowerShell, on Windows):
#   powershell -ExecutionPolicy Bypass -File scripts\package-portable.ps1
# Output:
#   desktop\release\DevCrew-0.8.0-windows-x64\        (the app folder)
#   desktop\release\DevCrew-0.8.0-windows-x64.zip     (send this file)
#
# A local model is not bundled. Install Ollama on the machine (ollama.com) and
# run "ollama pull llama3.2", then choose it in Settings -> Local AI.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$Version = (Select-String -Path "$Root\backend\app\config.py" -Pattern 'VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
$PythonVersion = "3.12.8"
$Out = "$Root\desktop\release\DevCrew-$Version-windows-x64"
$Zip = "$Out.zip"
$Build = "$Root\build-portable"

Write-Host "== DevCrew $Version standalone folder"

# 1. The interface must be built first.
if (-not (Test-Path "$Root\frontend\dist\index.html")) {
  Write-Host "== Building the interface"
  Push-Location "$Root\frontend"
  npm ci
  npm run build
  Pop-Location
}

# 2. Fresh output folders.
if (Test-Path $Out) { Remove-Item -Recurse -Force $Out }
if (Test-Path $Build) { Remove-Item -Recurse -Force $Build }
New-Item -ItemType Directory -Force -Path $Out, $Build | Out-Null

# 3. The Python runtime: the official embeddable package.
$PythonZip = "$Build\python.zip"
Write-Host "== Downloading Python $PythonVersion (embeddable)"
Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $PythonZip
Expand-Archive -Path $PythonZip -DestinationPath "$Out\python" -Force

# Turn on site-packages so pip can install into this copy.
$Pth = Get-ChildItem "$Out\python" -Filter "python*._pth" | Select-Object -First 1
$Lines = Get-Content $Pth.FullName | ForEach-Object {
  if ($_ -match "^#\s*import site") { "import site" } else { $_ }
}
if ($Lines -notcontains "import site") { $Lines += "import site" }
Set-Content -Path $Pth.FullName -Value $Lines

Write-Host "== Installing Python packages (this takes a few minutes)"
Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile "$Build\get-pip.py"
& "$Out\python\python.exe" "$Build\get-pip.py" --no-warn-script-location
& "$Out\python\python.exe" -m pip install --no-warn-script-location --disable-pip-version-check -r "$Root\requirements.txt"

# 4. The app files.
Write-Host "== Copying the app"
Copy-Item -Recurse "$Root\backend" "$Out\backend"
Copy-Item -Recurse "$Root\frontend\dist" "$Out\frontend\dist"
Get-ChildItem "$Out\backend" -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Copy-Item "$Root\README.md" "$Out\README.md"

@'
@echo off
rem DevCrew, portable copy. Double-click this file.
setlocal
cd /d "%~dp0"
set "DEVCREW_HOME=%~dp0data"
set "DEVCREW_FAKE="
echo Starting DevCrew. Your browser opens in a moment.
echo Keep this window open. Press Ctrl+C to stop.
start "" "http://127.0.0.1:8000"
cd /d "%~dp0backend"
"%~dp0python\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
'@ | Set-Content -Path "$Out\DevCrew.bat" -Encoding ASCII

@'
DevCrew is a team of AI agents that plans, writes, tests, reviews and documents code.

Start: double-click DevCrew.bat. The browser opens at http://127.0.0.1:8000.
Data: the "data" folder next to DevCrew.bat. Back it up.

Local AI, no internet: install Ollama from https://ollama.com, run
"ollama pull llama3.2" once, then open Settings -> Local AI and press Use.
Turn on Offline mode there to block cloud models.
'@ | Set-Content -Path "$Out\START-HERE.txt"

# 5. The ZIP to send.
Write-Host "== Packing the ZIP"
if (Test-Path $Zip) { Remove-Item -Force $Zip }
Compress-Archive -Path "$Out\*" -DestinationPath $Zip -CompressionLevel Optimal

Write-Host "== Done"
Write-Host "Folder: $Out"
Write-Host "File:   $Zip"
Write-Host ("Size:   {0:N0} MB" -f ((Get-Item $Zip).Length / 1MB))
