# Lab 4 teardown. Two modes:
#   Stop   (default) - end of a session: delete the interface-endpoints stack, stop the RDS instance.
#                      Keeps data and config; redeploy endpoints + start RDS next session.
#   Delete           - when the lab is done: delete the endpoints, dynamodb and databases stacks (RDS goes with it).
#                      S3 data (raw/rds, cdc, exports) is kept.
# Usage:
#   .\scripts\teardown\teardown-phase04.ps1                 # stop for today
#   .\scripts\teardown\teardown-phase04.ps1 -Mode Delete    # delete when the lab is done (asks to confirm)
#   .\scripts\teardown\teardown-phase04.ps1 -Mode Delete -Force
param(
    [ValidateSet('Stop', 'Delete')]
    [string]$Mode = 'Stop',
    [switch]$Force
)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$region      = $env:AWS_REGION
$dbId        = "$env:PROJECT-shop-db"
$stackEndpts = "$env:PROJECT-04-endpoints"
$stackDdb    = "$env:PROJECT-04-dynamodb"
$stackDb     = "$env:PROJECT-04-databases"

# Returns the stack status, or $null if the stack doesn't exist (query filter avoids an error on missing stacks).
function Get-StackStatus([string]$name) {
    $s = aws cloudformation describe-stacks --region $region `
        --query "Stacks[?StackName=='$name'].StackStatus | [0]" --output text
    if ($LASTEXITCODE -ne 0) { throw "describe-stacks failed" }
    if ($s -eq 'None' -or [string]::IsNullOrWhiteSpace($s)) { return $null }
    return $s
}

function Get-DbStatus {
    $s = aws rds describe-db-instances --region $region `
        --query "DBInstances[?DBInstanceIdentifier=='$dbId'].DBInstanceStatus | [0]" --output text
    if ($LASTEXITCODE -ne 0) { throw "describe-db-instances failed" }
    if ($s -eq 'None' -or [string]::IsNullOrWhiteSpace($s)) { return $null }
    return $s
}

function Remove-Stack([string]$name) {
    $status = Get-StackStatus $name
    if (-not $status) { Write-Host "Stack $name not found - skipping." -ForegroundColor DarkGray; return }
    Write-Host "Deleting stack $name ($status) ..." -ForegroundColor Yellow
    aws cloudformation delete-stack --region $region --stack-name $name
    if ($LASTEXITCODE -ne 0) { throw "delete-stack failed: $name" }
    aws cloudformation wait stack-delete-complete --region $region --stack-name $name
    if ($LASTEXITCODE -ne 0) {
        throw "Stack $name did not delete cleanly (status: $(Get-StackStatus $name)). Check its events in the console."
    }
    Write-Host "Deleted $name." -ForegroundColor Green
}

function Stop-Db {
    $status = Get-DbStatus
    if (-not $status) { Write-Host "RDS $dbId not found - skipping." -ForegroundColor DarkGray; return }

    # Can only stop from 'available'; wait out transitional states first.
    $deadline = (Get-Date).AddMinutes(20)
    while ($status -notin @('available', 'stopped', 'stopping') -and (Get-Date) -lt $deadline) {
        Write-Host "RDS is '$status' - waiting before stopping ..." -ForegroundColor DarkGray
        Start-Sleep -Seconds 20
        $status = Get-DbStatus
    }
    if ($status -eq 'available') {
        Write-Host "Stopping RDS $dbId ..." -ForegroundColor Yellow
        aws rds stop-db-instance --region $region --db-instance-identifier $dbId --output text --query "DBInstance.DBInstanceStatus" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "stop-db-instance failed" }
        $status = 'stopping'
    }
    switch ($status) {
        'stopped'  { Write-Host "RDS $dbId is stopped." -ForegroundColor Green }
        'stopping' { Write-Host "RDS $dbId is stopping (takes a few minutes)." -ForegroundColor Green }
        default    { throw "RDS $dbId is still '$status' after waiting - stop it manually." }
    }
    Write-Host "Note: AWS auto-starts a stopped instance after 7 days. Re-run this script or delete it before then." -ForegroundColor Cyan
}

if ($Mode -eq 'Stop') {
    Remove-Stack $stackEndpts      # interface endpoints bill per hour per AZ
    Stop-Db
}
else {
    if (-not $Force) {
        $answer = Read-Host "This deletes stacks $stackEndpts, $stackDdb and $stackDb (RDS instance + its secret, DynamoDB table). Type 'yes' to continue"
        if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 0 }
    }
    # Endpoints first (they may reference the databases stack's SGs), databases last.
    Remove-Stack $stackEndpts
    Remove-Stack $stackDdb
    Remove-Stack $stackDb
    if (Get-DbStatus) { Write-Warning "RDS $dbId still exists outside the stack - delete it manually." }
}

Write-Host "Phase 4 teardown ($Mode) done. Now run scripts\utils\check-costs.ps1." -ForegroundColor Green
