# Re-runnable: packages + uploads the transforms zip and job scripts, then deploys the stack.
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

& "$PSScriptRoot\package-transforms.ps1"

$jobScript = Join-Path $ProjectRoot 'src\transformation\glue_jobs\bronze_to_silver\bronze_to_silver.py'
aws s3 cp $jobScript "s3://$env:SCRIPTS_BUCKET/glue/jobs/bronze_to_silver.py"
if ($LASTEXITCODE -ne 0) { throw "Upload of bronze_to_silver.py failed" }

aws cloudformation deploy `
    --template-file (Join-Path $CfnDir '03-etl.yaml') `
    --stack-name "$env:PROJECT-03-etl" `
    --capabilities CAPABILITY_NAMED_IAM `
    --parameter-overrides "Project=$env:PROJECT" `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed" }


$goldjobScript = Join-Path $ProjectRoot 'src\transformation\glue_jobs\silver_to_gold\silver_to_gold.py'

aws s3 cp $goldjobScript "s3://$env:SCRIPTS_BUCKET/glue/jobs/silver_to_gold.py"

aws cloudformation describe-stacks --stack-name "$env:PROJECT-03-etl" --query "Stacks[0].StackStatus" --output text

