# Re-runnable: zips + uploads the SQS batcher Lambda, then deploys retailflow-05-streaming.
# Usage:  .\scripts\setup\deploy-phase05.ps1
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
. "$PSScriptRoot\..\utils\Publish-LambdaZip.ps1"

$stackName = "$env:PROJECT-05-streaming"

$batcherKey = Publish-LambdaZip -SourceDir (Join-Path $ProjectRoot 'src\streaming\lambdas\sqs_batcher') -Name 'sqs_batcher'
$cartsStreamArn = Get-StackOutput -StackName "$env:PROJECT-04-dynamodb" -OutputKey 'StreamArn'

aws cloudformation deploy `
    --template-file (Join-Path $CfnDir '05-streaming.yaml') `
    --stack-name $stackName `
    --capabilities CAPABILITY_NAMED_IAM `
    --parameter-overrides `
        "Project=$env:PROJECT" `
        "RawBucketName=$env:RAW_BUCKET" `
        "ScriptsBucketName=$env:SCRIPTS_BUCKET" `
        "BatcherCodeKey=$batcherKey" `
        "CartsStreamArn=$cartsStreamArn" `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $stackName" }

aws cloudformation describe-stacks --stack-name $stackName `
    --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
if ($LASTEXITCODE -ne 0) { throw "describe-stacks failed" }
