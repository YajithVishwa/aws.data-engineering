# Re-runnable: makes you a Lake Formation admin, uploads the PII job, deploys retailflow-08-security.
# Usage:  .\scripts\setup\deploy-phase08.ps1
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName = "$env:PROJECT-08-security"

$callerArn = aws sts get-caller-identity --query Arn --output text
if ($LASTEXITCODE -ne 0) { throw "get-caller-identity failed. Run 'aws login' first." }
if ($callerArn -match '^arn:aws:sts::(\d+):assumed-role/([^/]+)/') {
    $adminArn = "arn:aws:iam::$($Matches[1]):role/$($Matches[2])"
}
elseif ($callerArn -match ':root$') {
    throw "Lake Formation cannot use the root user as a data lake admin. Sign in as an IAM user or role."
}
else {
    $adminArn = $callerArn
}

# put-data-lake-settings REPLACES the admin list, so read the current admins and append to them.
$settings = aws lakeformation get-data-lake-settings --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "get-data-lake-settings failed" }
$admins = @($settings.DataLakeSettings.DataLakeAdmins | ForEach-Object { $_.DataLakePrincipalIdentifier })
if ($admins -notcontains $adminArn) {
    $settings.DataLakeSettings.DataLakeAdmins = @($settings.DataLakeSettings.DataLakeAdmins) + @(@{ DataLakePrincipalIdentifier = $adminArn })
    $settingsFile = Join-Path $env:TEMP 'retailflow-lf-settings.json'
    $settings.DataLakeSettings | ConvertTo-Json -Depth 10 | Set-Content -Path $settingsFile -Encoding ascii
    aws lakeformation put-data-lake-settings --data-lake-settings "file://$settingsFile"
    $exit = $LASTEXITCODE
    Remove-Item $settingsFile -Force
    if ($exit -ne 0) { throw "put-data-lake-settings failed" }
    Write-Host "Added $adminArn as a Lake Formation admin (existing admins kept)" -ForegroundColor Cyan
}

$jobScript = Join-Path $ProjectRoot 'src\governance\pii_detection\pii_detect.py'
aws s3 cp $jobScript "s3://$env:SCRIPTS_BUCKET/glue/jobs/pii_detect.py" --only-show-errors
if ($LASTEXITCODE -ne 0) { throw "Upload of pii_detect.py failed" }

aws cloudformation deploy `
    --template-file (Join-Path $CfnDir '08-security.yaml') `
    --stack-name $stackName `
    --capabilities CAPABILITY_NAMED_IAM `
    --parameter-overrides "Project=$env:PROJECT" `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $stackName" }

aws cloudformation describe-stacks --stack-name $stackName `
    --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
if ($LASTEXITCODE -ne 0) { throw "describe-stacks failed" }

Write-Host "Next: .\scripts\setup\lf-lockdown-customers.ps1 then aws glue start-job-run --job-name $env:PROJECT-pii-detect" -ForegroundColor Cyan
