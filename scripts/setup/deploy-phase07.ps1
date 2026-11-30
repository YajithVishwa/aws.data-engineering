# Re-runnable: deploys retailflow-07-orchestration. Triggers stay DISABLED unless asked, so nothing runs on its own.
# Usage:  .\scripts\setup\deploy-phase07.ps1 [-EnableTriggers]
param([switch]$EnableTriggers)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
. "$PSScriptRoot\..\utils\Publish-LambdaZip.ps1"

$stackName = "$env:PROJECT-07-orchestration"
$etlRoleArn = Get-StackOutput -StackName "$env:PROJECT-03-etl" -OutputKey 'GlueJobRoleArn'
$state = if ($EnableTriggers) { 'ENABLED' } else { 'DISABLED' }

aws cloudformation deploy `
    --template-file (Join-Path $CfnDir '07-orchestration.yaml') `
    --stack-name $stackName `
    --capabilities CAPABILITY_NAMED_IAM `
    --parameter-overrides `
        "Project=$env:PROJECT" `
        "RawBucketName=$env:RAW_BUCKET" `
        "GlueEtlRoleArn=$etlRoleArn" `
        "TriggersState=$state" `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $stackName" }

Write-Host "Triggers (S3 rule + nightly schedule): $state" -ForegroundColor Cyan
aws cloudformation describe-stacks --stack-name $stackName `
    --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
if ($LASTEXITCODE -ne 0) { throw "describe-stacks failed" }
