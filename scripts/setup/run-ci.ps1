# Runs CI: uploads the committed HEAD and starts CodeBuild, or runs the same checks locally.
# Usage:  .\scripts\setup\run-ci.ps1 [-Local]
param([switch]$Local)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

if ($Local) {
    Push-Location $ProjectRoot
    try {
        $cfnLint = Join-Path $ProjectRoot '.venv\Scripts\cfn-lint.exe'
        if (Test-Path $cfnLint) {
            & $cfnLint --format parseable (Get-ChildItem (Join-Path $CfnDir '*.yaml')).FullName
            if ($LASTEXITCODE -ne 0) { throw "cfn-lint failed" }
        }
        else {
            Write-Host "cfn-lint not installed, skipped (pip install cfn-lint)" -ForegroundColor Yellow
        }
        $parseErrors = @()
        foreach ($file in Get-ChildItem (Join-Path $ProjectRoot 'scripts') -Recurse -Filter *.ps1) {
            $tokens = $null
            $errors = $null
            [System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$errors) | Out-Null
            if ($errors) { $parseErrors += "$($file.Name): $($errors[0].Message)" }
        }
        if ($parseErrors) { throw "PowerShell parse errors:`n$($parseErrors -join "`n")" }
        & $python -m pytest tests/unit -q
        if ($LASTEXITCODE -ne 0) { throw "Unit tests failed" }
        Write-Host "Local CI passed" -ForegroundColor Green
    }
    finally {
        Pop-Location
    }
    exit 0
}

$project = "$env:PROJECT-ci"
$buildDir = Join-Path $ProjectRoot 'build'
$zip = Join-Path $buildDir 'source.zip'
New-Item -ItemType Directory -Force $buildDir | Out-Null

# git archive packs only committed, non-ignored files, so local data and project.env never leave the laptop.
git -C $ProjectRoot archive --format=zip -o $zip HEAD
if ($LASTEXITCODE -ne 0) { throw "git archive failed (commit your changes first; CI builds HEAD)" }
aws s3 cp $zip "s3://$env:SCRIPTS_BUCKET/ci/source.zip" --only-show-errors
if ($LASTEXITCODE -ne 0) { throw "Upload of source.zip failed" }

$commit = git -C $ProjectRoot rev-parse --short HEAD
$buildId = aws codebuild start-build --project-name $project --query build.id --output text
if ($LASTEXITCODE -ne 0) { throw "start-build failed" }
Write-Host "Started $buildId for commit $commit"

do {
    Start-Sleep -Seconds 15
    $build = aws codebuild batch-get-builds --ids $buildId `
        --query "builds[0].{Status:buildStatus,Phase:currentPhase}" --output json | ConvertFrom-Json
    Write-Host "  $($build.Phase) $($build.Status)"
} while ($build.Status -eq 'IN_PROGRESS')

aws codebuild batch-get-builds --ids $buildId `
    --query "builds[0].phases[?phaseType!='COMPLETED'].[phaseType,phaseStatus,to_string(durationInSeconds)]" --output table
if ($build.Status -ne 'SUCCEEDED') {
    Write-Host "Logs: aws logs tail /aws/codebuild/$project --since 30m" -ForegroundColor Yellow
    throw "Build $buildId finished with $($build.Status)"
}
Write-Host "CI passed for $commit; Glue artifacts published to s3://$env:SCRIPTS_BUCKET/glue/" -ForegroundColor Green
