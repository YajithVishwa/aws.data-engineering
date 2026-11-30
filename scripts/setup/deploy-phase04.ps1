# Re-runnable: deploys the Lab 4 RDS stack (retailflow-04-databases).
#   .\scripts\setup\deploy-phase04.ps1              # databases stack only
#   .\scripts\setup\deploy-phase04.ps1 -Endpoints   # also the interface endpoints stack (JDBC sessions only)
param([switch]$Endpoints)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$stackName      = "$env:PROJECT-04-databases"
$stackEndpoints = "$env:PROJECT-04-endpoints"

# --- Laptop IP (/32) ---------------------------------------------------------
# Use MY_IP from project.env if it's a real CIDR; otherwise look it up now.
$myIp = $env:MY_IP
if ($myIp -notmatch '^(\d{1,3}\.){3}\d{1,3}/32$') {
    $myIp = (Invoke-RestMethod -Uri 'https://checkip.amazonaws.com').Trim() + '/32'
}
Write-Host "Allowing 5432 from $myIp"

# --- Two default-VPC subnets in different AZs (DB subnet group needs >= 2 AZs) ---
$subnetsJson = aws ec2 describe-subnets `
    --filters "Name=vpc-id,Values=$env:AWS_VPC_ID" "Name=default-for-az,Values=true" `
    --query "Subnets[].{Id:SubnetId,Az:AvailabilityZone}" --output json
if ($LASTEXITCODE -ne 0) { throw "describe-subnets failed" }

$subnets = $subnetsJson | ConvertFrom-Json | Sort-Object Az
# Put the project subnet first, then add one from a different AZ
$primary = $subnets | Where-Object Id -eq $env:AWS_DEFAULT_SUBNET_ID
if (-not $primary) { throw "AWS_DEFAULT_SUBNET_ID not found in VPC $env:AWS_VPC_ID" }
$second = $subnets | Where-Object { $_.Az -ne $primary.Az } | Select-Object -First 1
if (-not $second) { throw "Need a second default subnet in another AZ" }
$subnetIds = "$($primary.Id),$($second.Id)"
Write-Host "Subnets: $subnetIds ($($primary.Az), $($second.Az))"

# --- Main route table of the default VPC (S3 gateway endpoint) ---------------
$routeTableId = aws ec2 describe-route-tables `
    --filters "Name=vpc-id,Values=$env:AWS_VPC_ID" "Name=association.main,Values=true" `
    --query "RouteTables[0].RouteTableId" --output text
if ($LASTEXITCODE -ne 0 -or $routeTableId -notmatch '^rtb-') { throw "Main route table not found in VPC $env:AWS_VPC_ID" }
Write-Host "Route table: $routeTableId"

# --- Deploy ------------------------------------------------------------------
aws cloudformation deploy `
    --template-file (Join-Path $CfnDir '04-databases.yaml') `
    --stack-name $stackName `
    --parameter-overrides `
        "VpcId=$env:AWS_VPC_ID" `
        "SubnetIds=$subnetIds" `
        "RouteTableId=$routeTableId" `
        "MyIpCidr=$myIp" `
        "ConnectionSubnetId=$($primary.Id)" `
        "ConnectionAvailabilityZone=$($primary.Az)" `
        "ScriptsBucketName=$env:SCRIPTS_BUCKET" `
        "RawBucketName=$env:RAW_BUCKET" `
    --capabilities CAPABILITY_NAMED_IAM `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $stackName" }

# --- Show outputs (endpoint + secret ARN for load_rds.py) ---------------------
aws cloudformation describe-stacks --stack-name $stackName `
    --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
if ($LASTEXITCODE -ne 0) { throw "describe-stacks failed" }

# --- Interface endpoints (only for JDBC sessions; teardown deletes them) -------
if ($Endpoints) {
    $glueSgId = aws cloudformation describe-stacks --stack-name $stackName `
        --query "Stacks[0].Outputs[?OutputKey=='GlueSecurityGroupId'].OutputValue | [0]" --output text
    if ($LASTEXITCODE -ne 0 -or $glueSgId -notmatch '^sg-') { throw "GlueSecurityGroupId output not found on $stackName" }

    aws cloudformation deploy `
        --template-file (Join-Path $CfnDir '04-endpoints.yaml') `
        --stack-name $stackEndpoints `
        --parameter-overrides `
            "VpcId=$env:AWS_VPC_ID" `
            "SubnetId=$env:AWS_DEFAULT_SUBNET_ID" `
            "GlueSecurityGroupId=$glueSgId" `
        --no-fail-on-empty-changeset
    if ($LASTEXITCODE -ne 0) { throw "Stack deploy failed: $stackEndpoints" }
    Write-Host "Endpoints up. Delete them after this session: .\scripts\teardown\teardown-phase04.ps1" -ForegroundColor Yellow
}