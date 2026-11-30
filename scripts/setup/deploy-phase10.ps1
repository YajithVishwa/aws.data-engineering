# Re-runnable: deploys the retailflow-ci CodeBuild project.
# Usage:  .\scripts\setup\deploy-phase10.ps1
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName = "$env:PROJECT-10-cicd"

aws cloudformation deploy `
    --template-file (Join-Path $CfnDir '10-cicd.yaml') `
    --stack-name $stackName `
    --capabilities CAPABILITY_NAMED_IAM `
    --parameter-overrides "Project=$env:PROJECT" `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $stackName" }

aws cloudformation describe-stacks --stack-name $stackName `
    --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
if ($LASTEXITCODE -ne 0) { throw "describe-stacks failed" }
Write-Host "Run CI with: .\scripts\setup\run-ci.ps1  (or -Local to run the same checks on this laptop)" -ForegroundColor Cyan
