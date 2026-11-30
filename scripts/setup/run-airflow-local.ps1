# Starts local Airflow (MWAA substitute) with your current `aws login` session.
# Usage:  .\scripts\setup\run-airflow-local.ps1 [-Down]
param([switch]$Down)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
. "$PSScriptRoot\..\utils\Publish-LambdaZip.ps1"

$compose = Join-Path $ProjectRoot 'local\docker-compose.yml'

if ($Down) {
    docker compose -f $compose --profile airflow down
    exit 0
}

# Session credentials go into this process's env vars only (docker compose passes them through), never to a file.
$exported = aws configure export-credentials --format env-no-export
if ($LASTEXITCODE -ne 0) { throw "Could not export credentials. Run 'aws login' first." }
foreach ($line in $exported) {
    $name, $value = $line -split '=', 2
    if ($name -and $value) { Set-Item -Path "env:$name" -Value $value }
}

$env:GLUE_ETL_ROLE_ARN = Get-StackOutput -StackName "$env:PROJECT-03-etl" -OutputKey 'GlueJobRoleArn'
$env:ALERTS_TOPIC_ARN = aws cloudformation list-exports --query "Exports[?Name=='retailflow-alerts-topic-arn'].Value" --output text
if ($LASTEXITCODE -ne 0) { throw "list-exports failed" }

docker compose -f $compose --profile airflow up -d
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

Write-Host "Airflow UI: http://localhost:8080 (admin password is printed in the container log)" -ForegroundColor Cyan
Write-Host "  docker compose -f local/docker-compose.yml --profile airflow logs airflow | Select-String password"
Write-Host "Session credentials expire; re-run this script after 'aws login' to refresh them."
