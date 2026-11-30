# Starts one pipeline run by hand (Step Functions or the Glue workflow) and optionally waits for it.
# Usage:  .\scripts\setup\start-pipeline.ps1 [-Engine StepFunctions|GlueWorkflow] [-Wait]
param(
    [ValidateSet('StepFunctions', 'GlueWorkflow')]
    [string]$Engine = 'StepFunctions',
    [switch]$Wait
)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
. "$PSScriptRoot\..\utils\Publish-LambdaZip.ps1"

$stackName = "$env:PROJECT-07-orchestration"

if ($Engine -eq 'GlueWorkflow') {
    $workflow = Get-StackOutput -StackName $stackName -OutputKey 'GlueWorkflowName'
    $runId = aws glue start-workflow-run --name $workflow --query RunId --output text
    if ($LASTEXITCODE -ne 0) { throw "start-workflow-run failed" }
    Write-Host "Started workflow $workflow run $runId"
    if (-not $Wait) { exit 0 }
    do {
        Start-Sleep -Seconds 30
        $run = aws glue get-workflow-run --name $workflow --run-id $runId --query "Run.{Status:Status,Stats:Statistics}" --output json | ConvertFrom-Json
        Write-Host "  $($run.Status) succeeded=$($run.Stats.SucceededActions) failed=$($run.Stats.FailedActions) running=$($run.Stats.RunningActions)"
    } while ($run.Status -eq 'RUNNING')
    exit 0
}

$pipelineArn = Get-StackOutput -StackName $stackName -OutputKey 'PipelineArn'
$name = "manual-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
$executionArn = aws stepfunctions start-execution --state-machine-arn $pipelineArn --name $name `
    --input '{"trigger": "manual"}' --query executionArn --output text
if ($LASTEXITCODE -ne 0) { throw "start-execution failed" }
Write-Host "Started $executionArn"
if (-not $Wait) { exit 0 }

do {
    Start-Sleep -Seconds 30
    $status = aws stepfunctions describe-execution --execution-arn $executionArn --query status --output text
    Write-Host "  $status"
} while ($status -eq 'RUNNING')

aws stepfunctions get-execution-history --execution-arn $executionArn --reverse-order --max-items 15 `
    --query "events[?contains(type, 'StateEntered') || contains(type, 'Failed')].[timestamp,type,stateEnteredEventDetails.name]" --output table
