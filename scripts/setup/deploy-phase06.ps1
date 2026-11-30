# Builds the Athena Iceberg star schema in retailflow_gold (dims, SCD2 customers, fact).
# Usage:  .\scripts\setup\deploy-phase06.ps1                    # first load
#         .\scripts\setup\deploy-phase06.ps1 -SimulateChanges   # change 25 customers, re-run SCD2 + fact
param([switch]$SimulateChanges)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$star = 'src\analytics\athena\star'

$files = @("$star\01_create_star.sql", "$star\02_load_dims.sql", "$star\03_scd2_customers.sql", "$star\05_load_fact.sql")
if ($SimulateChanges) {
    $files = @("$star\04_simulate_customer_changes.sql", "$star\03_scd2_customers.sql", "$star\05_load_fact.sql", "$star\06_star_queries.sql")
}

Push-Location $ProjectRoot
try {
    & $python -m src.analytics.athena.run_sql @files
    if ($LASTEXITCODE -ne 0) { throw "Athena star schema load failed" }
}
finally {
    Pop-Location
}
