# Run at the start and end of every session.
# Shows: Free plan credits left, month-to-date usage by service (before credits), today's usage,
# and any RetailFlow resources that cost money while idle.
# Note: each Cost Explorer API call costs $0.01 (this script makes 2).
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$today = Get-Date
$monthStart = $today.ToString('yyyy-MM-01')
$tomorrow = $today.AddDays(1).ToString('yyyy-MM-dd')
$todayStr = $today.ToString('yyyy-MM-dd')
$noCredits = '{"Not":{"Dimensions":{"Key":"RECORD_TYPE","Values":["Credit","Refund"]}}}'
$tmp = New-TemporaryFile
Set-Content -Path $tmp -Value $noCredits -Encoding ascii

Write-Host "== Free plan ==" -ForegroundColor Cyan
aws freetier get-account-plan-state --region us-east-1 `
    --query "{Plan:accountPlanType,Status:accountPlanStatus,CreditsLeftUSD:accountPlanRemainingCredits.amount,Expires:accountPlanExpirationDate}" --output table

Write-Host "`n== Month-to-date usage by service (before credits) ==" -ForegroundColor Cyan
aws ce get-cost-and-usage --region us-east-1 --time-period Start=$monthStart,End=$tomorrow `
    --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE `
    --filter "file://$tmp" `
    --query "ResultsByTime[0].Groups[?to_number(Metrics.UnblendedCost.Amount) > ``0.001``].[Keys[0],Metrics.UnblendedCost.Amount]" `
    --output table

Write-Host "`n== Today ($todayStr) usage (before credits; lags several hours) ==" -ForegroundColor Cyan
aws ce get-cost-and-usage --region us-east-1 --time-period Start=$todayStr,End=$tomorrow `
    --granularity DAILY --metrics UnblendedCost --filter "file://$tmp" `
    --query "ResultsByTime[0].Total.UnblendedCost.Amount" --output text
Remove-Item $tmp

Write-Host "`n== Idle-cost resources in $env:AWS_REGION (should be empty after teardown) ==" -ForegroundColor Cyan
$r = $env:AWS_REGION
function Show-Idle([string]$label, [string[]]$cliArgs) {
    $ErrorActionPreference = 'Continue'   # PS 5.1 turns native stderr into errors under 'Stop'
    $out = (& aws @cliArgs --region $r --output text 2>&1) | Out-String
    if ($out -match 'service control policy') { $out = '(service blocked on Free plan)' }
    elseif ([string]::IsNullOrWhiteSpace($out) -or $out.Trim() -eq 'None') { $out = '-' }
    Write-Host ("{0,-32} {1}" -f $label, $out.Trim())
}
Show-Idle 'Redshift Serverless workgroups' @('redshift-serverless','list-workgroups','--query','workgroups[].workgroupName')
Show-Idle 'DMS replication instances'      @('dms','describe-replication-instances','--query','ReplicationInstances[].ReplicationInstanceIdentifier')
Show-Idle 'Kinesis streams'                @('kinesis','list-streams','--query','StreamNames')
Show-Idle 'Firehose streams'               @('firehose','list-delivery-streams','--query','DeliveryStreamNames')
Show-Idle 'EMR Serverless apps (active)'   @('emr-serverless','list-applications','--query',"applications[?state!='TERMINATED'].[name,state]")
Show-Idle 'RDS instances (status)'         @('rds','describe-db-instances','--query','DBInstances[].[DBInstanceIdentifier,DBInstanceStatus]')
Show-Idle 'NAT gateways'                   @('ec2','describe-nat-gateways','--filter','Name=state,Values=available','--query','NatGateways[].NatGatewayId')
$active = foreach ($id in (aws glue list-sessions --region $r --query 'Ids' --output text) -split '\s+' | Where-Object { $_ }) {
    $st = aws glue get-session --id $id --region $r --query 'Session.Status' --output text
    if ($st -notin @('STOPPED','TIMEOUT','FAILED')) { "$id=$st" }
}
Write-Host ("{0,-32} {1}" -f 'Glue sessions (active)', $(if ($active) { $active -join ', ' } else { '-' }))
