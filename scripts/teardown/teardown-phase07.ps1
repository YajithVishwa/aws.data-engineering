# Deletes retailflow-07-orchestration and stops local Airflow.
# Usage:  .\scripts\teardown\teardown-phase07.ps1 [-Force]
param([switch]$Force)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName = "$env:PROJECT-07-orchestration"

if (-not $Force) {
    $answer = Read-Host "This deletes stack $stackName (state machine, rule, schedule, Glue workflow) and stops local Airflow. Type 'yes' to continue"
    if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 0 }
}

aws cloudformation delete-stack --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "delete-stack failed: $stackName" }
aws cloudformation wait stack-delete-complete --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "Stack delete did not complete: $stackName" }
Write-Host "Deleted $stackName"

docker compose -f (Join-Path $ProjectRoot 'local\docker-compose.yml') --profile airflow down
