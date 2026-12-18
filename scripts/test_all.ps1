$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Invoke-Native {
    param([string]$Program, [string[]]$Arguments)
    Write-Host "`n> $Program $($Arguments -join ' ')" -ForegroundColor Cyan
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE : $Program $($Arguments -join ' ')" }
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
Write-Host "`n[4/9] Running ML model tests" -ForegroundColor Cyan
Invoke-Native "python" @("-m", "pytest", "ml\test_model.py", "ml\test_triage_model.py", "-q")

Write-Host "`n[5/9] Running H1 baseline-rule threshold regression tests" -ForegroundColor Cyan
Invoke-Native "python" @("-m", "pytest", "tests\test_h1_fever_thresholds.py", "-q")

Write-Host "`n[6/9] Installing frontend dependencies"
Push-Location "web\frontend"
try {
    Invoke-Native "npm" @("ci")
    Write-Host "`n[7/9] Checking frontend dependency vulnerabilities"
    Invoke-Native "npm" @("audit", "--audit-level=high")
    Write-Host "`n[8/9] Building the production frontend"
    Invoke-Native "npm" @("run", "build")
} finally { Pop-Location }

Write-Host "`n[9/9] Validating Compose and building the deployment image"
Invoke-Native "docker" @("compose", "config", "--quiet")
Invoke-Native "docker" @("build", "--tag", "queuesense:test", ".")
Write-Host "`nChecking the running local API health endpoint"
try {
    $health = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 10
    if ($health.database -ne "connected") { throw "Database health is not connected: $($health | ConvertTo-Json -Compress)" }
    Write-Host ($health | ConvertTo-Json -Compress)
} catch { throw "Local API health check failed at http://localhost:8000/health. $($_.Exception.Message)" }

Write-Host "`n========== ALL QUEUESENSE CHECKS PASSED ==========" -ForegroundColor Green
Write-Host "Backend workflow, ML, H1 regression, frontend build/audit, Docker build, and live health checks passed."
