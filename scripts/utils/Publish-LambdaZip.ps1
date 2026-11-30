# Helpers dot-sourced by the deploy scripts.
#   Publish-LambdaZip: zips a folder's .py files and uploads them under a content hash, so a code change
#                      gives a new S3 key and CloudFormation updates the function.
#   Get-StackOutput:   reads one output from a deployed stack.
function Publish-LambdaZip {
    param(
        [Parameter(Mandatory)][string]$SourceDir,
        [Parameter(Mandatory)][string]$Name
    )
    $buildDir = Join-Path $ProjectRoot 'build'
    New-Item -ItemType Directory -Force $buildDir | Out-Null
    $zip = Join-Path $buildDir "$Name.zip"
    $files = Get-ChildItem $SourceDir -Filter *.py -File
    if (-not $files) { throw "No .py files in $SourceDir" }
    Compress-Archive -Path $files.FullName -DestinationPath $zip -Force

    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash.Substring(0, 12).ToLower()
    $key = "lambda/$Name-$hash.zip"
    aws s3 cp $zip "s3://$env:SCRIPTS_BUCKET/$key" --only-show-errors
    if ($LASTEXITCODE -ne 0) { throw "Upload of $Name.zip failed" }
    return $key
}

function Get-StackOutput {
    param(
        [Parameter(Mandatory)][string]$StackName,
        [Parameter(Mandatory)][string]$OutputKey
    )
    $value = aws cloudformation describe-stacks --stack-name $StackName `
        --query "Stacks[0].Outputs[?OutputKey=='$OutputKey'].OutputValue | [0]" --output text
    if ($LASTEXITCODE -ne 0 -or $value -eq 'None' -or [string]::IsNullOrWhiteSpace($value)) {
        throw "Output $OutputKey not found on stack $StackName"
    }
    return $value
}
