# Re-runnable: deploys retailflow-09-monitoring, sets log retention and creates the CloudTrail Athena table.
# Usage:  .\scripts\setup\deploy-phase09.ps1 [-SkipAthena]
param([switch]$SkipAthena)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName = "$env:PROJECT-09-monitoring"
$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

aws cloudformation deploy `
    --template-file (Join-Path $CfnDir '09-monitoring.yaml') `
    --stack-name $stackName `
    --parameter-overrides "Project=$env:PROJECT" `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $stackName" }

& "$PSScriptRoot\set-log-retention.ps1" -Days 7

if (-not $SkipAthena) {
    Push-Location $ProjectRoot
    try {
        & $python -m src.analytics.athena.run_sql 'src\monitoring\cloudtrail\01_cloudtrail_table.sql'
        if ($LASTEXITCODE -ne 0) { throw "CloudTrail Athena table creation failed" }
    }
    finally {
        Pop-Location
    }
}

aws cloudformation describe-stacks --stack-name $stackName `
    --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
if ($LASTEXITCODE -ne 0) { throw "describe-stacks failed" }
Write-Host "Dashboard: https://$env:AWS_REGION.console.aws.amazon.com/cloudwatch/home?region=$env:AWS_REGION#dashboards/dashboard/$env:PROJECT-operations" -ForegroundColor Cyan
