# Lab 6 local warehouse: starts Postgres (Redshift substitute) and loads the star schema.
# Usage:  .\scripts\setup\run-warehouse-local.ps1 [-SimulateChanges 25] [-Down]
param(
    [int]$SimulateChanges = 0,
    [switch]$Down
)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$compose = Join-Path $ProjectRoot 'local\docker-compose.yml'
$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

if ($Down) {
    docker compose -f $compose --profile warehouse down
    exit 0
}

docker compose -f $compose --profile warehouse up -d
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

$deadline = (Get-Date).AddMinutes(2)
do {
    docker compose -f $compose --profile warehouse exec -T postgres pg_isready -U dw_admin -d retailflow_dw | Out-Null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $deadline)
if ($LASTEXITCODE -ne 0) { throw "Postgres did not become ready" }

Push-Location $ProjectRoot
try {
    if ($SimulateChanges -gt 0) {
        & $python -m src.warehouse.postgres.load_local --simulate-changes $SimulateChanges
    }
    else {
        & $python -m src.warehouse.postgres.load_local
    }
    if ($LASTEXITCODE -ne 0) { throw "Local warehouse load failed" }
}
finally {
    Pop-Location
}
