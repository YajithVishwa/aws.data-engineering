# Runs the platform health check (scripts/utils/verify_platform.py).
# Usage:  .\scripts\utils\verify-platform.ps1 [-SkipAthena]
param([switch]$SkipAthena)
. "$PSScriptRoot\Load-ProjectEnv.ps1"

$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$verifyArgs = @('-m', 'scripts.utils.verify_platform')
if ($SkipAthena) { $verifyArgs += '--skip-athena' }

Push-Location $ProjectRoot
try {
    & $python @verifyArgs
    if ($LASTEXITCODE -ne 0) { throw "Platform verification found failures" }
}
finally {
    Pop-Location
}
