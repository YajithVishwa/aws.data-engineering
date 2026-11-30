# Moves retailflow_curated.customers from IAM-only access to Lake Formation grants (and back with -Undo).
# Usage:  .\scripts\setup\lf-lockdown-customers.ps1 [-Undo]
param([switch]$Undo)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
. "$PSScriptRoot\..\utils\Publish-LambdaZip.ps1"

$database = 'retailflow_curated'
$table = 'customers'

function Invoke-LakeFormation {
    param(
        [Parameter(Mandatory)][string]$Action,
        [Parameter(Mandatory)][string]$Principal,
        [Parameter(Mandatory)][string[]]$Permissions
    )
    $resourceFile = Join-Path $env:TEMP 'retailflow-lf-resource.json'
    @{ Table = @{ DatabaseName = $database; Name = $table } } | ConvertTo-Json -Depth 5 |
        Set-Content -Path $resourceFile -Encoding ascii
    aws lakeformation $Action `
        --principal "DataLakePrincipalIdentifier=$Principal" `
        --permissions $Permissions `
        --resource "file://$resourceFile"
    $exit = $LASTEXITCODE
    Remove-Item $resourceFile -Force
    if ($exit -ne 0) { throw "$Action for $Principal failed" }
}

if ($Undo) {
    Invoke-LakeFormation -Action 'grant-permissions' -Principal 'IAM_ALLOWED_PRINCIPALS' -Permissions @('ALL')
    Write-Host "$database.$table is back under IAM-only access control" -ForegroundColor Cyan
    exit 0
}

# Grant the ETL role first, then revoke IAM_ALLOWED_PRINCIPALS, so the Glue jobs never lose access.
$etlRoleArn = Get-StackOutput -StackName "$env:PROJECT-03-etl" -OutputKey 'GlueJobRoleArn'
Invoke-LakeFormation -Action 'grant-permissions' -Principal $etlRoleArn -Permissions @('SELECT', 'DESCRIBE', 'ALTER', 'INSERT', 'DELETE')
Invoke-LakeFormation -Action 'revoke-permissions' -Principal 'IAM_ALLOWED_PRINCIPALS' -Permissions @('ALL')
Write-Host "$database.$table is now governed by Lake Formation grants only" -ForegroundColor Cyan

aws lakeformation list-permissions --resource-type TABLE `
    --query "PrincipalResourcePermissions[?Resource.Table.Name=='$table' || Resource.TableWithColumns.Name=='$table' || Resource.DataCellsFilter.TableName=='$table'].[Principal.DataLakePrincipalIdentifier,join(',',Permissions)]" `
    --output table
