# Run after scripts/setup.ps1. Keep the optional training stack isolated from OCR.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Run scripts\setup.ps1 first." }
& $python -m pip install --target .venv/layout-libs --no-deps --no-compile -r backend/requirements-adapter.txt
if ($LASTEXITCODE -ne 0) { throw "Adapter dependencies could not be installed." }
& $python scripts/layout_base.py
if ($LASTEXITCODE -ne 0) { throw "Base model verification failed." }
$env:PYTHONPATH = (Resolve-Path .venv/layout-libs).Path
& $python -c "import torch, transformers, safetensors; print('PyTorch', torch.__version__, 'Transformers', transformers.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Check the installed training libraries." }
