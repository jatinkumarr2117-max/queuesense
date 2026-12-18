$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)][string]$Program,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    Write-Host "`n> $Program $($Arguments -join ' ')" -ForegroundColor Cyan
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE : $Program $($Arguments -join ' ')"
    }
}

Write-Host "`n========== QUEUESENSE FULL TEST RUN ==========" -ForegroundColor Green
Write-Host "Repository: $RepoRoot"

$env:QS_AUTH_SECRET = "queuesense-test-secret-only-not-for-production-32chars"
$env:QS_STAFF_PASSWORD = "queuesense-test-staff-password"
$env:QS_ADMIN_PASSWORD = "queuesense-test-admin-password"
$env:QS_CLINICIAN_PASSWORD = "queuesense-test-clinician-password"
$env:PYTHONPATH = "$RepoRoot\backend;$RepoRoot\ml;$RepoRoot"

Write-Host "`n[1/8] Installing backend and ML test dependencies"
Invoke-Native "python" @("-m", "pip", "install", "-r", "backend\requirements-dev.txt", "-r", "ml\requirements.txt")

Write-Host "`n[2/8] Training synthetic ML models"
Invoke-Native "python" @("-m", "ml.train")
Invoke-Native "python" @("-m", "ml.triage_train")

Write-Host "`n[3/8] Running backend API and end-to-end workflow tests"
Invoke-Native "python" @("-m", "pytest", "backend\test_flow.py", "-q")

Write-Host "`n[4/8] Running ML model and clinical-safety rule tests"
Invoke-Native "python" @("-m", "pytest", "ml\test_model.py", "ml\test_triage_model.py", "-q")

Write-Host "`n[5/8] Installing frontend dependencies"
Push-Location "web\frontend"
try {
    Invoke-Native "npm" @("ci")
    Write-Host "`n[6/8] Checking frontend dependency vulnerabilities"
    Invoke-Native "npm" @("audit", "--audit-level=high")
    Write-Host "`n[7/8] Building the production frontend"
    Invoke-Native "npm" @("run", "build")
}
finally {
    Pop-Location
}

Write-Host "`n[8/8] Validating Compose and building the deployment image"
Invoke-Native "docker" @("compose", "config", "--quiet")
Invoke-Native "docker" @("build", "--tag", "queuesense:test", ".")

Write-Host "`nChecking the running local API health endpoint"
try {
    $health = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 10
    if ($health.status -ne "ok" -and $health.database -ne "connected") {
        throw "Health endpoint returned an unexpected response: $($health | ConvertTo-Json -Compress)"
    }
    Write-Host ($health | ConvertTo-Json -Compress)
}
catch {
    throw "Local API health check failed at http://localhost:8000/health. $($_.Exception.Message)"
}

Write-Host "`n========== ALL QUEUESENSE CHECKS PASSED ==========" -ForegroundColor Green
Write-Host "Backend workflow, ML, frontend build/audit, Docker build, and live health checks passed."
