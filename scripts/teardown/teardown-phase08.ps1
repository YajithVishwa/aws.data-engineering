# Undoes the Lab 8 lockdowns, empties the secure bucket and deletes retailflow-08-security.
# Usage:  .\scripts\teardown\teardown-phase08.ps1 [-Force]
param([switch]$Force)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName = "$env:PROJECT-08-security"
$secureBucket = "$env:PROJECT-$env:AWS_ACCOUNT_ID-secure"
$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

if (-not $Force) {
    Write-Host "This will:" -ForegroundColor Yellow
    Write-Host "  - restore IAM_ALLOWED_PRINCIPALS on retailflow_curated.customers"
    Write-Host "  - reset the S3 gateway endpoint policy"
    Write-Host "  - permanently delete every object version in $secureBucket"
    Write-Host "  - delete stack $stackName (the KMS key is scheduled for deletion, not deleted at once)"
    $answer = Read-Host "Type 'yes' to continue"
    if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 0 }
}

try { & "$PSScriptRoot\..\setup\lf-lockdown-customers.ps1" -Undo }
catch { Write-Warning "Lake Formation undo skipped: $_" }
try { & "$PSScriptRoot\..\setup\apply-s3-endpoint-policy.ps1" -Reset }
catch { Write-Warning "S3 endpoint policy reset skipped: $_" }

& $python (Join-Path $ProjectRoot 'scripts\utils\empty_bucket.py') $secureBucket
if ($LASTEXITCODE -ne 0) { throw "Emptying $secureBucket failed" }

aws cloudformation delete-stack --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "delete-stack failed: $stackName" }
aws cloudformation wait stack-delete-complete --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw "Stack delete did not complete: $stackName" }
Write-Host "Deleted $stackName. KMS key is pending deletion (7 days); cancel with aws kms cancel-key-deletion if needed." -ForegroundColor Cyan
