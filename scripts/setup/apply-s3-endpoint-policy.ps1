# Restricts the default VPC's S3 gateway endpoint to this account's buckets (-Reset restores full access).
# Usage:  .\scripts\setup\apply-s3-endpoint-policy.ps1 [-Reset]
param([switch]$Reset)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"
. "$PSScriptRoot\..\utils\Publish-LambdaZip.ps1"

$endpointId = Get-StackOutput -StackName "$env:PROJECT-04-databases" -OutputKey 'S3GatewayEndpointId'

if ($Reset) {
    aws ec2 modify-vpc-endpoint --vpc-endpoint-id $endpointId --reset-policy
    if ($LASTEXITCODE -ne 0) { throw "reset-policy failed on $endpointId" }
    Write-Host "Endpoint $endpointId policy reset to full access" -ForegroundColor Cyan
    exit 0
}

$policy = @{
    Version   = '2012-10-17'
    Statement = @(
        @{
            Sid       = 'OwnAccountBuckets'
            Effect    = 'Allow'
            Principal = '*'
            Action    = 's3:*'
            Resource  = '*'
            Condition = @{ StringEquals = @{ 'aws:ResourceAccount' = $env:AWS_ACCOUNT_ID } }
        },
        # Glue workers inside the VPC still need AWS-owned buckets for their libraries.
        @{
            Sid       = 'AwsManagedGlueAndYumAssets'
            Effect    = 'Allow'
            Principal = '*'
            Action    = @('s3:GetObject', 's3:ListBucket')
            Resource  = @(
                'arn:aws:s3:::aws-glue-*',
                'arn:aws:s3:::aws-glue-*/*',
                "arn:aws:s3:::amazonlinux-2-repos-$env:AWS_REGION/*",
                "arn:aws:s3:::al2023-repos-$env:AWS_REGION-*/*"
            )
        }
    )
}

$policyFile = Join-Path $env:TEMP 'retailflow-s3-endpoint-policy.json'
$policy | ConvertTo-Json -Depth 10 | Set-Content -Path $policyFile -Encoding ascii
aws ec2 modify-vpc-endpoint --vpc-endpoint-id $endpointId --policy-document "file://$policyFile"
$exit = $LASTEXITCODE
Remove-Item $policyFile -Force
if ($exit -ne 0) { throw "modify-vpc-endpoint failed on $endpointId" }

Write-Host "Endpoint $endpointId now only reaches buckets owned by this account (plus AWS Glue assets)" -ForegroundColor Cyan
Write-Host "Undo with: .\scripts\setup\apply-s3-endpoint-policy.ps1 -Reset"
