# Lab 11: rebuilds the platform phase by phase, then runs the health check.
# Usage:  .\scripts\setup\rebuild-all.ps1                       # phases 0-10, RDS skipped
#         .\scripts\setup\rebuild-all.ps1 -From 5 -To 9 -IncludeRds
param(
    [ValidateRange(0, 10)][int]$From = 0,
    [ValidateRange(0, 10)][int]$To = 10,
    [switch]$IncludeRds,
    [switch]$EnableTriggers,
    [switch]$SkipVerify
)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

$acct = aws sts get-caller-identity --query Account --output text
if ($acct -ne $env:AWS_ACCOUNT_ID) {
    throw "Logged in to account $acct but config expects $env:AWS_ACCOUNT_ID. Run 'aws login' first."
}

function Deploy-Template {
    param(
        [Parameter(Mandatory)][string]$StackName,
        [Parameter(Mandatory)][string]$File,
        [string[]]$Params = @()
    )
    $deployArgs = @(
        'cloudformation', 'deploy',
        '--stack-name', $StackName,
        '--template-file', (Join-Path $CfnDir $File),
        '--capabilities', 'CAPABILITY_NAMED_IAM',
        '--no-fail-on-empty-changeset'
    )
    if ($Params.Count -gt 0) { $deployArgs += @('--parameter-overrides') + $Params }
    aws @deployArgs
    if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $StackName" }
}

$phases = [ordered]@{
    0  = { & "$PSScriptRoot\deploy-phase00.ps1" }
    1  = { Deploy-Template -StackName "$env:PROJECT-01-data-lake" -File '01-data-lake.yaml' }
    2  = {
        Deploy-Template -StackName "$env:PROJECT-02-catalog-athena" -File '02-catalog-athena.yaml' -Params @(
            "RawBucketName=$env:RAW_BUCKET",
            "AthenaResultsBucketName=$env:ATHENA_RESULTS_BUCKET"
        )
    }
    3  = { & "$PSScriptRoot\deploy-phase03.ps1" }
    4  = {
        Deploy-Template -StackName "$env:PROJECT-04-dynamodb" -File '04-dynamodb.yaml'
        if ($IncludeRds) { & "$PSScriptRoot\deploy-phase04.ps1" }
        else { Write-Host "  RDS skipped (pass -IncludeRds to create retailflow-shop-db)" -ForegroundColor DarkGray }
    }
    5  = { & "$PSScriptRoot\deploy-phase05.ps1" }
    6  = { & "$PSScriptRoot\deploy-phase06.ps1" }
    7  = { & "$PSScriptRoot\deploy-phase07.ps1" -EnableTriggers:$EnableTriggers }
    8  = { & "$PSScriptRoot\deploy-phase08.ps1" }
    9  = { & "$PSScriptRoot\deploy-phase09.ps1" }
    10 = { & "$PSScriptRoot\deploy-phase10.ps1" }
}

$started = Get-Date
foreach ($phase in $phases.Keys) {
    if ($phase -lt $From -or $phase -gt $To) { continue }
    Write-Host "`n==> Phase $phase" -ForegroundColor Cyan
    $phaseStart = Get-Date
    & $phases[$phase]
    Write-Host ("    phase {0} done in {1:n0}s" -f $phase, ((Get-Date) - $phaseStart).TotalSeconds) -ForegroundColor Green
}
Write-Host ("`nRebuild of phases {0}-{1} finished in {2:n1} min" -f $From, $To, ((Get-Date) - $started).TotalMinutes) -ForegroundColor Green

if (-not $SkipVerify) {
    Push-Location $ProjectRoot
    try {
        & $python -m scripts.utils.verify_platform
    }
    finally {
        Pop-Location
    }
}
