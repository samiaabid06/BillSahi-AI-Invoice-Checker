# Prepares BillSahi on Windows. Run it once from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Add -Dev to also install the test tools.
param([switch]$Dev, [switch]$Semantic)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Stop-WithMessage($Text) {
    Write-Host ""
    Write-Host $Text -ForegroundColor Yellow
    exit 1
}

function Invoke-Checked($Text, [scriptblock]$Command) {
    Write-Host ""
    Write-Host $Text -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage "This step failed: $Text Read the message above, fix the problem and run the script again." }
}

# 1. Find Python 3.12 or 3.13
$python = $null
foreach ($candidate in @(@("py", "-3.13"), @("py", "-3.12"), @("python"), @("python3"))) {
    if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
    $extra = @($candidate | Select-Object -Skip 1)
    try { $version = & $candidate[0] @extra -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null } catch { continue }
    if ($version -in @("3.12", "3.13")) { $python = $candidate; break }
}
if (-not $python) {
    Stop-WithMessage "Python 3.12 or 3.13 was not found. Install Python 3.13 (64-bit) from https://www.python.org/downloads/ , tick 'Add python.exe to PATH', open a new PowerShell window and run this script again."
}
$pythonExtra = @($python | Select-Object -Skip 1)
Write-Host "Using Python $version"

# 2. Python packages
$venvPython = if ($IsLinux -or $IsMacOS) { ".venv/bin/python" } else { ".venv\Scripts\python.exe" }
if (-not (Test-Path $venvPython)) {
    Invoke-Checked "Creating the Python environment." { & $python[0] @pythonExtra -m venv .venv }
}
Invoke-Checked "Installing the backend packages. The first time takes a few minutes." { & $venvPython -m pip install --disable-pip-version-check -r backend/requirements.txt }
if ($Dev) {
    Invoke-Checked "Installing the test tools." { & $venvPython -m pip install --disable-pip-version-check -r backend/requirements-dev.txt }
}

if ($Semantic) {
    Invoke-Checked "Installing the optional local MiniLM comparison model." { & $venvPython scripts/semantic.py }
}

# 3. Web app. A ready build is included, so Node.js is only needed to change the web app.
if ($Dev -or -not (Test-Path "frontend/dist/index.html")) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Stop-WithMessage "The web app is not built, and Node.js was not found. Install the LTS version from https://nodejs.org and run this script again."
    }
    Push-Location frontend
    try {
        Invoke-Checked "Installing the web app packages." { npm.cmd ci }
        Invoke-Checked "Building the web app." { npm.cmd run build }
    } finally { Pop-Location }
}

# 4. Settings
if (Test-Path ".env") {
    Write-Host ""
    Write-Host "Your .env file already exists, so it was not changed."
} else {
    $values = & $venvPython -c "import secrets; print(secrets.token_urlsafe(48)); print(secrets.token_urlsafe(9))"
    $text = Get-Content ".env.example" -Raw
    $text = $text -replace "(?m)^JWT_SECRET=.*$", "JWT_SECRET=$($values[0])" -replace "(?m)^SEED_PASSWORD=.*$", "SEED_PASSWORD=$($values[1])"
    [IO.File]::WriteAllText((Join-Path (Get-Location) ".env"), $text)
    Write-Host ""
    Write-Host "Sample users (all three have the same password):" -ForegroundColor Green
    Write-Host "  uploader@company.example"
    Write-Host "  reviewer@company.example"
    Write-Host "  admin@company.example"
    Write-Host "The first login password is in the .env file, after SEED_PASSWORD."
}

Write-Host ""
Write-Host "Setup is complete. Start the app with:" -ForegroundColor Green
Write-Host "  powershell -ExecutionPolicy Bypass -File scripts\start.ps1"
