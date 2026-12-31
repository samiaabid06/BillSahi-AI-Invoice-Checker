# Runs all tests. Needs setup.ps1 -Dev first. Add -Browser to also test the app in a real browser and retake the screenshots.
#   powershell -ExecutionPolicy Bypass -File scripts\test.ps1
param([switch]$Browser)

Set-Location (Split-Path $PSScriptRoot -Parent)
$venvPython = if ($IsLinux -or $IsMacOS) { ".venv/bin/python" } else { ".venv\Scripts\python.exe" }
& $venvPython -m pytest backend/tests
if ($LASTEXITCODE -ne 0) { exit 1 }
if ($Browser) {
    & $venvPython -m playwright install chromium
    & $venvPython scripts/take_screenshots.py
    exit $LASTEXITCODE
}
