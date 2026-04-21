[CmdletBinding()]
param(
    [string]$ResourceGroup = "dealnotes-rg-20260419",
    [string]$AcrName = "dealnotesacr260419",
    [string]$ContainerAppName = "dealnotes-api",
    [string]$ImageRepository = "dealnotes-api",
    [string]$StorageAccountName = "dealnotesweb260419",
    [string]$BackendPath = "backend",
    [string]$FrontendPath = "frontend",
    [string]$ImageTag = "",
    [string[]]$AdditionalCorsOrigins = @(
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ),
    [switch]$SkipBackend,
    [switch]$SkipFrontend,
    [switch]$SkipCors
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Resolve-AzCliPath {
    $cmd = Get-Command az -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }

    $candidates = @(
        "$env:ProgramFiles\Microsoft SDKs\Azure\CLI2\wbin\az.cmd",
        "$env:ProgramFiles(x86)\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) {
            return $candidate
        }
    }

    throw "Azure CLI not found. Install it first, then run `az login`."
}

function Invoke-AzChecked {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments,
        [switch]$CaptureOutput
    )

    if ($CaptureOutput) {
        $output = & $script:AzCliPath @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed: az $($Arguments -join ' ')"
        }
        return $output
    }

    & $script:AzCliPath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed: az $($Arguments -join ' ')"
    }
}

if (-not $ImageTag) {
    $ImageTag = Get-Date -Format "yyyyMMddHHmmss"
}

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendFullPath = Join-Path $repoRoot $BackendPath
$frontendFullPath = Join-Path $repoRoot $FrontendPath
$frontendDistPath = Join-Path $frontendFullPath "dist"

if (-not (Test-Path $backendFullPath)) {
    throw "Backend path not found: $backendFullPath"
}
if (-not (Test-Path $frontendFullPath)) {
    throw "Frontend path not found: $frontendFullPath"
}

$script:AzCliPath = Resolve-AzCliPath
Write-Host "Using Azure CLI: $AzCliPath" -ForegroundColor Cyan

Write-Host "Checking Azure login..." -ForegroundColor Cyan
Invoke-AzChecked -CaptureOutput -Arguments @("account", "show", "--only-show-errors") | Out-Null

$imageWithTag = "$ImageRepository`:$ImageTag"
$imageReference = "$AcrName.azurecr.io/$imageWithTag"

if (-not $SkipBackend) {
    Write-Host "[1/5] Building backend image in ACR: $imageWithTag" -ForegroundColor Yellow
    Invoke-AzChecked -Arguments @(
        "acr", "build",
        "--registry", $AcrName,
        "--image", $imageWithTag,
        $backendFullPath
    )

    Write-Host "[2/5] Updating Container App image: $imageReference" -ForegroundColor Yellow
    Invoke-AzChecked -Arguments @(
        "containerapp", "update",
        "--name", $ContainerAppName,
        "--resource-group", $ResourceGroup,
        "--image", $imageReference,
        "--only-show-errors"
    )
}

$apiFqdn = (Invoke-AzChecked -CaptureOutput -Arguments @(
        "containerapp", "show",
        "--name", $ContainerAppName,
        "--resource-group", $ResourceGroup,
        "--query", "properties.configuration.ingress.fqdn",
        "-o", "tsv",
        "--only-show-errors"
    ) | Out-String).Trim()

if ([string]::IsNullOrWhiteSpace($apiFqdn)) {
    throw "Could not resolve Container App FQDN."
}

$apiBaseUrl = "https://$apiFqdn/api"
$apiHealthUrl = "https://$apiFqdn/health"

if (-not $SkipFrontend) {
    Write-Host "[3/5] Building frontend with VITE_API_BASE_URL=$apiBaseUrl" -ForegroundColor Yellow
    Push-Location $frontendFullPath
    try {
        $env:VITE_API_BASE_URL = $apiBaseUrl
        npm run build
        if ($LASTEXITCODE -ne 0) {
            throw "Frontend build failed."
        }
    }
    finally {
        Remove-Item Env:VITE_API_BASE_URL -ErrorAction SilentlyContinue
        Pop-Location
    }

    if (-not (Test-Path $frontendDistPath)) {
        throw "Frontend dist folder not found: $frontendDistPath"
    }

    Write-Host "[4/5] Uploading frontend dist to storage static website..." -ForegroundColor Yellow
    $storageKey = (Invoke-AzChecked -CaptureOutput -Arguments @(
            "storage", "account", "keys", "list",
            "--resource-group", $ResourceGroup,
            "--account-name", $StorageAccountName,
            "--query", "[0].value",
            "-o", "tsv",
            "--only-show-errors"
        ) | Out-String).Trim()

    if ([string]::IsNullOrWhiteSpace($storageKey)) {
        throw "Unable to fetch storage account key for $StorageAccountName."
    }

    Invoke-AzChecked -Arguments @(
        "storage", "blob", "upload-batch",
        "--account-name", $StorageAccountName,
        "--account-key", $storageKey,
        "--destination", '$web',
        "--source", $frontendDistPath,
        "--overwrite",
        "--only-show-errors"
    )
}

$webUrl = (Invoke-AzChecked -CaptureOutput -Arguments @(
        "storage", "account", "show",
        "--name", $StorageAccountName,
        "--resource-group", $ResourceGroup,
        "--query", "primaryEndpoints.web",
        "-o", "tsv",
        "--only-show-errors"
    ) | Out-String).Trim()

if ([string]::IsNullOrWhiteSpace($webUrl)) {
    throw "Could not resolve frontend web endpoint."
}

$webOrigin = $webUrl.TrimEnd("/")

if (-not $SkipCors) {
    $origins = @($webOrigin) + $AdditionalCorsOrigins
    $origins = $origins |
        Where-Object { -not [string]::IsNullOrWhiteSpace($_) } |
        ForEach-Object { $_.Trim() } |
        Select-Object -Unique
    $corsValue = [string]::Join(",", $origins)

    Write-Host "[5/5] Updating API_CORS_ORIGINS..." -ForegroundColor Yellow
    Invoke-AzChecked -Arguments @(
        "containerapp", "update",
        "--name", $ContainerAppName,
        "--resource-group", $ResourceGroup,
        "--set-env-vars", "API_CORS_ORIGINS=$corsValue",
        "--only-show-errors"
    )
}

Write-Host "Running smoke checks..." -ForegroundColor Cyan
$health = Invoke-RestMethod -Uri $apiHealthUrl -Method Get -TimeoutSec 30
if ($health.status -ne "ok") {
    throw "Backend health check failed. Expected status=ok."
}

$frontResponse = Invoke-WebRequest -Uri $webUrl -UseBasicParsing -TimeoutSec 30
if ($frontResponse.StatusCode -ne 200) {
    throw "Frontend smoke check failed. HTTP status: $($frontResponse.StatusCode)"
}

Write-Host ""
Write-Host "Deploy complete." -ForegroundColor Green
Write-Host "Frontend: $webUrl"
Write-Host "API: https://$apiFqdn"
Write-Host "Docs: https://$apiFqdn/docs"
if ($SkipBackend) {
    Write-Host "Backend image: (skipped backend build/update)"
}
else {
    Write-Host "Backend image: $imageReference"
}
