# Deletes retailflow-05-streaming and stops the local streaming containers. S3 data is kept.
# Usage:  .\scripts\teardown\teardown-phase05.ps1 [-Force]
param([switch]$Force)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName = "$env:PROJECT-05-streaming"

if (-not $Force) {
    $answer = Read-Host "This deletes stack $stackName (queues and their messages, Lambda, pipe). Type 'yes' to continue"
    if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 0 }
}

aws cloudformation delete-stack --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "delete-stack failed: $stackName" }
aws cloudformation wait stack-delete-complete --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "Stack $stackName did not delete cleanly" }

docker compose -f (Join-Path $ProjectRoot 'local\docker-compose.yml') --profile streaming down
Write-Host "Phase 5 teardown done. S3 data under events/orders/ is kept." -ForegroundColor Green
