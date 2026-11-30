# Phase 0: deploy cost guardrails + audit trail.
# Usage:  .\scripts\setup\deploy-phase00.ps1
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

# Make sure we are in the expected account before creating anything.
$acct = aws sts get-caller-identity --query Account --output text
if ($acct -ne $env:AWS_ACCOUNT_ID) {
    throw "Logged in to account $acct but config expects $env:AWS_ACCOUNT_ID. Run 'aws login' first."
}

$stacks = @(
    @{ Name = "$env:PROJECT-00-guardrails";  File = '00-guardrails.yaml';  Params = @("AlertEmail=$env:ALERT_EMAIL") },
    @{ Name = "$env:PROJECT-00-audit-trail"; File = '00-audit-trail.yaml'; Params = @() }
)

foreach ($s in $stacks) {
    $template = Join-Path $CfnDir $s.File
    Write-Host "`n==> Deploying $($s.Name) from $($s.File)" -ForegroundColor Cyan
    $deployArgs = @(
        'cloudformation', 'deploy',
        '--region', $env:AWS_REGION,
        '--stack-name', $s.Name,
        '--template-file', $template,
        '--no-fail-on-empty-changeset',
        '--tags', "project=$env:PROJECT", 'phase=00'
    )
    if ($s.Params.Count -gt 0) { $deployArgs += @('--parameter-overrides') + $s.Params }
    aws @deployArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Deploy failed. Recent stack events:" -ForegroundColor Red
        aws cloudformation describe-stack-events --region $env:AWS_REGION --stack-name $s.Name `
            --query "StackEvents[?contains(ResourceStatus,'FAILED')].[LogicalResourceId,ResourceStatusReason]" --output table
        exit 1
    }
}

Write-Host "`nPhase 0 deployed. Check $env:ALERT_EMAIL and click 'Confirm subscription' in the SNS email." -ForegroundColor Green
