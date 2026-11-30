# Lab 9 incident drills: break something on purpose, watch the alert arrive, then fix it.
#   1 poison messages -> DLQ alarm      2 Glue job failure -> EventBridge rule
#   3 low DQ score -> EventBridge rule   4 Lambda writes to a missing bucket -> errors alarm
# Usage:  .\scripts\drills\break-and-fix.ps1 -Drill 1          then   -Drill 1 -Restore
param(
    [Parameter(Mandatory)][ValidateRange(1, 4)][int]$Drill,
    [switch]$Restore
)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
. "$PSScriptRoot\..\utils\Publish-LambdaZip.ps1"

$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$function = "$env:PROJECT-sqs-batcher"

function Set-BatcherBucket {
    param([Parameter(Mandatory)][string]$Bucket)
    $envFile = Join-Path $env:TEMP 'retailflow-batcher-env.json'
    @{ Variables = @{ RAW_BUCKET = $Bucket; PREFIX = 'events/orders' } } | ConvertTo-Json -Depth 5 |
        Set-Content -Path $envFile -Encoding ascii
    aws lambda update-function-configuration --function-name $function --environment "file://$envFile" --query LastUpdateStatus --output text
    $exit = $LASTEXITCODE
    Remove-Item $envFile -Force
    if ($exit -ne 0) { throw "update-function-configuration failed" }
    aws lambda wait function-updated --function-name $function
}

switch ($Drill) {
    1 {
        $dlqUrl = aws sqs get-queue-url --queue-name "$env:PROJECT-order-events-dlq" --query QueueUrl --output text
        if ($LASTEXITCODE -ne 0) { throw "DLQ not found. Deploy phase 5 first." }
        if ($Restore) {
            aws sqs purge-queue --queue-url $dlqUrl
            if ($LASTEXITCODE -ne 0) { throw "purge-queue failed" }
            Write-Host "DLQ purged. The alarm returns to OK within ~5 minutes." -ForegroundColor Green
            break
        }
        Push-Location $ProjectRoot
        try {
            & $python scripts\ingest\send_order_events.py --count 20 --poison 6
            if ($LASTEXITCODE -ne 0) { throw "send_order_events failed" }
        }
        finally {
            Pop-Location
        }
        Write-Host "Drill 1: poison messages fail 3 receives then land in the DLQ (~10 min)." -ForegroundColor Yellow
        Write-Host "Expect: alarm $env:PROJECT-order-events-dlq-not-empty -> SNS email. Investigate with:"
        Write-Host "  aws sqs receive-message --queue-url $dlqUrl --max-number-of-messages 5"
    }
    2 {
        if ($Restore) {
            Write-Host "Drill 2 changes nothing permanent. Re-run the job normally to clear the state." -ForegroundColor Green
            break
        }
        $argsFile = Join-Path $env:TEMP 'retailflow-job-args.json'
        @{ '--RAW_BUCKET' = "$env:PROJECT-does-not-exist-$env:AWS_ACCOUNT_ID" } | ConvertTo-Json |
            Set-Content -Path $argsFile -Encoding ascii
        $runId = aws glue start-job-run --job-name "$env:PROJECT-bronze-to-silver" `
            --arguments "file://$argsFile" --query JobRunId --output text
        $exit = $LASTEXITCODE
        Remove-Item $argsFile -Force
        if ($exit -ne 0) { throw "start-job-run failed" }
        Write-Host "Drill 2: bronze-to-silver run $runId reads a bucket that does not exist." -ForegroundColor Yellow
        Write-Host "Expect: rule $env:PROJECT-glue-job-failed -> SNS email. Investigate with:"
        Write-Host "  .\.venv\Scripts\python.exe -m src.monitoring.logs_insights.run_query glue_job_errors --hours 1"
    }
    3 {
        if ($Restore) {
            Write-Host "Drill 3 changes nothing. Fix the ruleset in 03-etl.yaml to raise the score." -ForegroundColor Green
            break
        }
        $roleArn = Get-StackOutput -StackName "$env:PROJECT-03-etl" -OutputKey 'GlueJobRoleArn'
        $sourceFile = Join-Path $env:TEMP 'retailflow-dq-source.json'
        @{ GlueTable = @{ DatabaseName = 'retailflow_curated'; TableName = 'orders' } } | ConvertTo-Json -Depth 5 |
            Set-Content -Path $sourceFile -Encoding ascii
        $runId = aws glue start-data-quality-ruleset-evaluation-run --data-source "file://$sourceFile" `
            --role $roleArn --ruleset-names "$env:PROJECT-silver-orders-dq" --number-of-workers 2 --query RunId --output text
        $exit = $LASTEXITCODE
        Remove-Item $sourceFile -Force
        if ($exit -ne 0) { throw "start-data-quality-ruleset-evaluation-run failed" }
        Write-Host "Drill 3: DQ evaluation $runId on silver orders." -ForegroundColor Yellow
        Write-Host "Expect: if the score is below 0.8, rule $env:PROJECT-dq-low-score -> SNS email."
    }
    4 {
        if ($Restore) {
            Set-BatcherBucket -Bucket $env:RAW_BUCKET
            Write-Host "Batcher RAW_BUCKET restored to $env:RAW_BUCKET" -ForegroundColor Green
            break
        }
        Set-BatcherBucket -Bucket "$env:PROJECT-does-not-exist-$env:AWS_ACCOUNT_ID"
        Push-Location $ProjectRoot
        try {
            & $python scripts\ingest\send_order_events.py --count 50 --poison 0
            if ($LASTEXITCODE -ne 0) { throw "send_order_events failed" }
        }
        finally {
            Pop-Location
        }
        Write-Host "Drill 4: batcher writes to a missing bucket, every batch fails." -ForegroundColor Yellow
        Write-Host "Expect: alarm $env:PROJECT-sqs-batcher-errors, then backlog alarm. Investigate with:"
        Write-Host "  .\.venv\Scripts\python.exe -m src.monitoring.logs_insights.run_query batcher_errors --hours 1"
        Write-Host "Fix with: .\scripts\drills\break-and-fix.ps1 -Drill 4 -Restore"
    }
}
