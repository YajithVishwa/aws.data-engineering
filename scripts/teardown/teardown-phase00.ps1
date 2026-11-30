# Removes Phase 0 stacks. Only run this at the very END of the project (guardrails should stay on).
# Usage:  .\scripts\teardown\teardown-phase00.ps1
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$answer = Read-Host "This deletes budgets, anomaly alerts, the CloudTrail trail and the logs bucket. Type 'yes' to continue"
if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 0 }

# Bucket must be emptied before CloudFormation can delete it.
Write-Host "Emptying s3://$env:LOGS_BUCKET ..." -ForegroundColor Yellow
aws s3 rm "s3://$env:LOGS_BUCKET" --recursive --region $env:AWS_REGION

foreach ($name in @("$env:PROJECT-00-audit-trail", "$env:PROJECT-00-guardrails")) {
    Write-Host "Deleting stack $name ..." -ForegroundColor Yellow
    aws cloudformation delete-stack --region $env:AWS_REGION --stack-name $name
    aws cloudformation wait stack-delete-complete --region $env:AWS_REGION --stack-name $name
}
Write-Host "Phase 0 removed." -ForegroundColor Green
