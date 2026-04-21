[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [switch]$InstallDeps
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repoRoot

function Ensure-FileFromExample {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Target,
        [Parameter(Mandatory = $true)]
        [string]$Example
    )

    if (Test-Path $Target) {
        return
    }
    if (-not (Test-Path $Example)) {
        throw "Missing example file: $Example"
    }
    Copy-Item -Path $Example -Destination $Target
    Write-Host "Created $Target from $Example"
}

Ensure-FileFromExample -Target "backend/.env" -Example "backend/.env.example"
Ensure-FileFromExample -Target "frontend/.env" -Example "frontend/.env.example"

if ($InstallDeps) {
    Write-Host "Installing Python dependencies..." -ForegroundColor Cyan
    & $PythonExe -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        throw "Python dependency install failed."
    }

    Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location "frontend"
    try {
        npm install
        if ($LASTEXITCODE -ne 0) {
            throw "npm install failed."
        }
    }
    finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "Local setup prep complete." -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:"
Write-Host "1) Initialize DB (optional seed):"
Write-Host "   $PythonExe backend/scripts/init_db.py --with-seed"
Write-Host ""
Write-Host "2) Start backend:"
Write-Host "   cd backend"
Write-Host "   $PythonExe -m uvicorn app.main:app --reload --port 8000"
Write-Host ""
Write-Host "3) In a second terminal, start frontend:"
Write-Host "   cd frontend"
Write-Host "   npm run dev"
Write-Host ""
Write-Host "App URLs:"
Write-Host "   API docs:  http://localhost:8000/docs"
Write-Host "   Frontend:  http://localhost:5173"
