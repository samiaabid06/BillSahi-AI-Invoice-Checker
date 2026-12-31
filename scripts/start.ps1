# Starts BillSahi and opens it in the browser. Press Ctrl+C to stop.
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1
param([int]$Port = 8000, [switch]$NoBrowser, [switch]$Layout)

Set-Location (Split-Path $PSScriptRoot -Parent)
$venvPython = if ($IsLinux -or $IsMacOS) { ".venv/bin/python" } else { ".venv\Scripts\python.exe" }
if (-not (Test-Path $venvPython) -or -not (Test-Path ".env")) {
    Write-Host "Run scripts\setup.ps1 first." -ForegroundColor Yellow
    exit 1
}

if ($Layout) {
    foreach ($item in @(".venv/layout-libs/transformers", "models/layoutlmv3-base/model.safetensors", "models/gst-adapter/adapter.safetensors")) {
        if (-not (Test-Path $item)) { throw "Missing $item. Run scripts\setup-layout.ps1 first." }
    }
    $env:PYTHONPATH = (Resolve-Path .venv/layout-libs).Path
    $env:MODEL_DIR = (Resolve-Path models/gst-adapter).Path
    $env:OMP_NUM_THREADS = "3"
    $env:HF_HUB_OFFLINE = "1"
}

if (-not $NoBrowser) {
    Start-Job -ArgumentList $Port {
        param($Port)
        foreach ($i in 1..60) {
            try {
                Invoke-WebRequest "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
                Start-Process "http://127.0.0.1:$Port"
                break
            } catch { Start-Sleep -Seconds 1 }
        }
    } | Out-Null
}

Write-Host "BillSahi is starting on http://127.0.0.1:$Port"
Write-Host "Keep this window open. Press Ctrl+C to stop."
# One worker only: the background thread that reads the bills lives inside this process.
& $venvPython -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port $Port --workers 1 --no-access-log
