# Deletes retailflow-09-monitoring and the retailflow_audit Athena database. CloudTrail files are kept.
# Usage:  .\scripts\teardown\teardown-phase09.ps1 [-Force]
param([switch]$Force)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName = "$env:PROJECT-09-monitoring"
$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

if (-not $Force) {
    $answer = Read-Host "This deletes stack $stackName (rules, alarms, dashboard) and the retailflow_audit Athena table. Type 'yes' to continue"
    if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 0 }
}

aws cloudformation delete-stack --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "delete-stack failed: $stackName" }
aws cloudformation wait stack-delete-complete --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "Stack $stackName did not delete cleanly" }

$dropFile = Join-Path $env:TEMP 'retailflow-drop-audit.sql'
"DROP TABLE IF EXISTS retailflow_audit.cloudtrail_logs;`nDROP DATABASE IF EXISTS retailflow_audit;" |
    Set-Content -Path $dropFile -Encoding ascii
Push-Location $ProjectRoot
try {
    & $python -m src.analytics.athena.run_sql $dropFile
    if ($LASTEXITCODE -ne 0) { throw "Dropping retailflow_audit failed" }
}
finally {
    Pop-Location
    Remove-Item $dropFile -Force
}
Write-Host "Phase 9 teardown done. CloudTrail log files in the logs bucket are kept." -ForegroundColor Green
