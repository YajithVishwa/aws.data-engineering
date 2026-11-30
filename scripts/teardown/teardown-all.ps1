# Lab 11: tears everything down in reverse order. Data and guardrails are kept unless asked.
# Usage:  .\scripts\teardown\teardown-all.ps1 [-IncludeData] [-IncludeGuardrails] [-Force]
param(
    [switch]$IncludeData,
    [switch]$IncludeGuardrails,
    [switch]$Force
)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$region = $env:AWS_REGION
$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

$acct = aws sts get-caller-identity --query Account --output text
if ($acct -ne $env:AWS_ACCOUNT_ID) {
    throw "Logged in to account $acct but config expects $env:AWS_ACCOUNT_ID. Run 'aws login' first."
}

function Get-StackStatus([string]$name) {
    $s = aws cloudformation describe-stacks --region $region `
        --query "Stacks[?StackName=='$name'].StackStatus | [0]" --output text 2>$null
    if ($LASTEXITCODE -ne 0 -or $s -eq 'None' -or [string]::IsNullOrWhiteSpace($s)) { return $null }
    return $s
}

function Remove-Stack([string]$name) {
    $status = Get-StackStatus $name
    if (-not $status) { Write-Host "  $name not found, skipped" -ForegroundColor DarkGray; return }
    Write-Host "  deleting $name ($status)" -ForegroundColor Yellow
    aws cloudformation delete-stack --region $region --stack-name $name
    if ($LASTEXITCODE -ne 0) { throw "delete-stack failed: $name" }
    aws cloudformation wait stack-delete-complete --region $region --stack-name $name
    if ($LASTEXITCODE -ne 0) { throw "Stack $name did not delete cleanly (status: $(Get-StackStatus $name))" }
}

function Clear-Buckets([string[]]$buckets) {
    & $python (Join-Path $ProjectRoot 'scripts\utils\empty_bucket.py') @buckets
    if ($LASTEXITCODE -ne 0) { throw "Emptying buckets failed" }
}

$lakeBuckets = @($env:RAW_BUCKET, $env:CURATED_BUCKET, $env:ANALYTICS_BUCKET, $env:ATHENA_RESULTS_BUCKET, $env:SCRIPTS_BUCKET)

if (-not $Force) {
    Write-Host "Teardown plan for account $env:AWS_ACCOUNT_ID ($region):" -ForegroundColor Yellow
    Write-Host "  - stacks 10, 09, 08, 07, 05, 04 (endpoints, dynamodb, databases + RDS), 03, 02"
    Write-Host "  - Lake Formation lockdown undone, S3 endpoint policy reset, local containers stopped"
    if ($IncludeData) {
        Write-Host "  - PERMANENTLY deletes every object version in: $($lakeBuckets -join ', ') and the secure bucket"
        Write-Host "  - Athena star tables dropped, stack 01 (data lake buckets) deleted"
    }
    else {
        Write-Host "  - data lake buckets and stack 01 are kept (pass -IncludeData to remove them)"
    }
    if ($IncludeGuardrails) { Write-Host "  - Phase 0 guardrails, CloudTrail trail and logs bucket deleted" }
    else { Write-Host "  - Phase 0 guardrails (budgets, alerts, CloudTrail) are kept" }
    $answer = Read-Host "Type the account ID to continue"
    if ($answer -ne $env:AWS_ACCOUNT_ID) { Write-Host 'Cancelled.'; exit 0 }
}

Write-Host "`n==> Phase 10" -ForegroundColor Cyan
Remove-Stack "$env:PROJECT-10-cicd"

Write-Host "`n==> Phase 9" -ForegroundColor Cyan
if (Get-StackStatus "$env:PROJECT-09-monitoring") { & "$PSScriptRoot\teardown-phase09.ps1" -Force }

Write-Host "`n==> Phase 8" -ForegroundColor Cyan
if (Get-StackStatus "$env:PROJECT-08-security") { & "$PSScriptRoot\teardown-phase08.ps1" -Force }

Write-Host "`n==> Phase 7" -ForegroundColor Cyan
Remove-Stack "$env:PROJECT-07-orchestration"
docker compose -f (Join-Path $ProjectRoot 'local\docker-compose.yml') --profile airflow --profile streaming --profile warehouse --profile spark down 2>$null

Write-Host "`n==> Phase 6" -ForegroundColor Cyan
if ($IncludeData) {
    $dropFile = Join-Path $env:TEMP 'retailflow-drop-star.sql'
    @('fact_sales', 'dim_customer', 'dim_product', 'dim_date', 'customer_overrides') |
        ForEach-Object { "DROP TABLE IF EXISTS retailflow_gold.$_;" } |
        Set-Content -Path $dropFile -Encoding ascii
    Push-Location $ProjectRoot
    try {
        & $python -m src.analytics.athena.run_sql $dropFile
    }
    finally {
        Pop-Location
        Remove-Item $dropFile -Force
    }
}
else {
    Write-Host "  Athena star tables kept (data stays in the analytics bucket)" -ForegroundColor DarkGray
}

Write-Host "`n==> Phase 5" -ForegroundColor Cyan
Remove-Stack "$env:PROJECT-05-streaming"

Write-Host "`n==> Phase 4" -ForegroundColor Cyan
Remove-Stack "$env:PROJECT-04-endpoints"
Remove-Stack "$env:PROJECT-04-dynamodb"
Remove-Stack "$env:PROJECT-04-databases"

Write-Host "`n==> Phase 3" -ForegroundColor Cyan
Remove-Stack "$env:PROJECT-03-etl"

Write-Host "`n==> Phase 2" -ForegroundColor Cyan
Remove-Stack "$env:PROJECT-02-catalog-athena"

if ($IncludeData) {
    Write-Host "`n==> Phase 1" -ForegroundColor Cyan
    Clear-Buckets $lakeBuckets
    Remove-Stack "$env:PROJECT-01-data-lake"
}

if ($IncludeGuardrails) {
    Write-Host "`n==> Phase 0" -ForegroundColor Cyan
    Clear-Buckets @($env:LOGS_BUCKET)
    Remove-Stack "$env:PROJECT-00-audit-trail"
    Remove-Stack "$env:PROJECT-00-guardrails"
}

Write-Host "`nTeardown finished. Run .\scripts\utils\check-costs.ps1 to confirm nothing is still billing." -ForegroundColor Green
