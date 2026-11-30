# Dot-source this file:  . "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
# Reads config/project.env into $env: variables, expanding ${VAR} references.

$ErrorActionPreference = 'Stop'
$script:ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $script:ProjectRoot 'config\project.env'

if (-not (Test-Path $envFile)) {
    throw "Missing $envFile. Copy config\project.env.example to config\project.env and fill it in."
}

foreach ($line in Get-Content $envFile) {
    $trimmed = $line.Trim()
    if ($trimmed -eq '' -or $trimmed.StartsWith('#')) { continue }
    $idx = $trimmed.IndexOf('=')
    if ($idx -lt 1) { continue }
    $key = $trimmed.Substring(0, $idx).Trim()
    $value = $trimmed.Substring($idx + 1).Trim()
    $value = [regex]::Replace($value, '\$\{(\w+)\}', {
        param($m)
        $v = [Environment]::GetEnvironmentVariable($m.Groups[1].Value)
        if ($null -eq $v) { '' } else { $v }
    })
    [Environment]::SetEnvironmentVariable($key, $value)
}

$global:ProjectRoot = $script:ProjectRoot
$global:CfnDir = Join-Path $script:ProjectRoot 'infrastructure\cloudformation'
Write-Host "Loaded project env: PROJECT=$env:PROJECT REGION=$env:AWS_REGION ACCOUNT=$env:AWS_ACCOUNT_ID" -ForegroundColor DarkGray
