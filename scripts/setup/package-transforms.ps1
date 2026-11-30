# Zips retailflow_transforms (modules at the zip root, so jobs can `from cleaning import ...`)
# and uploads it to s3://<scripts-bucket>/glue/libs/ for --extra-py-files.
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$src = Join-Path $ProjectRoot 'src\transformation\retailflow_transforms'
$buildDir = Join-Path $ProjectRoot 'build'
$zip = Join-Path $buildDir 'retailflow_transforms.zip'

New-Item -ItemType Directory -Force $buildDir | Out-Null
$files = Get-ChildItem $src -Filter *.py -File   # skips __pycache__
Compress-Archive -Path $files.FullName -DestinationPath $zip -Force

aws s3 cp $zip "s3://$env:SCRIPTS_BUCKET/glue/libs/retailflow_transforms.zip"
if ($LASTEXITCODE -ne 0) { throw "Upload of retailflow_transforms.zip failed" }
