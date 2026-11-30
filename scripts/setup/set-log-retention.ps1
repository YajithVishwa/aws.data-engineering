# Sets a retention period on RetailFlow log groups (the default is never expire, which keeps billing).
# Usage:  .\scripts\setup\set-log-retention.ps1 [-Days 7]
param([int]$Days = 7)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$prefixes = @(
    "/aws/lambda/$env:PROJECT-",
    '/aws-glue/',
    "/aws/vendedlogs/states/$env:PROJECT-",
    '/aws/vendedlogs/pipes/',
    '/aws/crawler'
)

foreach ($prefix in $prefixes) {
    $groups = aws logs describe-log-groups --log-group-name-prefix $prefix `
        --query "logGroups[].[logGroupName, to_string(retentionInDays)]" --output text
    if ($LASTEXITCODE -ne 0) { throw "describe-log-groups failed for $prefix" }
    foreach ($line in ($groups | Where-Object { $_ })) {
        $name, $current = $line -split "`t"
        if ($current -eq "$Days") { continue }
        aws logs put-retention-policy --log-group-name $name --retention-in-days $Days
        if ($LASTEXITCODE -ne 0) { throw "put-retention-policy failed for $name" }
        Write-Host "  $name : $current -> $Days days"
    }
}
Write-Host "Log retention set to $Days days for RetailFlow log groups" -ForegroundColor Green
