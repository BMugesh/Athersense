param(
    [switch]$DemoOnly,
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

$PythonExe = "C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

Write-Host "[AetherSense Phase 9.0] Verifying reproducible E2E demonstrator scenarios..." -ForegroundColor Cyan
& $PythonExe "$RepoRoot\run_phase9_demo.py"
if ($LASTEXITCODE -ne 0) {
    throw "Phase 9.0 E2E demonstrator check failed."
}

if ($DemoOnly) {
    Write-Host "[AetherSense Phase 9.0] Demo verification complete. Report written to simulation/outputs/phase9_0/phase9_demo_report.json" -ForegroundColor Green
    exit 0
}

$DistIndex = Join-Path $RepoRoot "dashboard\dist\index.html"
if (-not (Test-Path $DistIndex)) {
    Write-Host "[AetherSense Phase 9.0] Building frontend dashboard bundle..." -ForegroundColor Yellow
    Push-Location "$RepoRoot\dashboard"
    npm run build
    Pop-Location
}

Write-Host "[AetherSense Phase 9.0] Starting FastAPI digital twin backend + UI at http://$($BindHost):$Port" -ForegroundColor Green
& $PythonExe "$RepoRoot\run_aethersense.py" serve --host $BindHost --port $Port
