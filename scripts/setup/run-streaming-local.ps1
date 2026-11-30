# Lab 5 local streaming (LocalStack Kinesis/Firehose + Kafka + Spark), one step at a time.
# Usage:  .\scripts\setup\run-streaming-local.ps1 -Step up | kinesis | reshard | firehose | kafka | spark | down
param(
    [ValidateSet('up', 'kinesis', 'reshard', 'firehose', 'kafka', 'spark', 'down')]
    [string]$Step = 'up',
    [int]$Limit = 2000
)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$compose = Join-Path $ProjectRoot 'local\docker-compose.yml'
$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
Push-Location $ProjectRoot
try {
    switch ($Step) {
        'up' {
            docker compose -f $compose --profile streaming up -d
            if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }
        }
        'kinesis' {
            & $python -m src.streaming.kinesis.producer --limit $Limit
            if ($LASTEXITCODE -ne 0) { throw "Kinesis producer failed" }
            & $python -m src.streaming.kinesis.consumer
            if ($LASTEXITCODE -ne 0) { throw "Kinesis consumer failed" }
        }
        'reshard' {
            & $python -m src.streaming.kinesis.reshard --target 4
            if ($LASTEXITCODE -ne 0) { throw "Reshard failed" }
            & $python -m src.streaming.kinesis.producer --limit 500
            & $python -m src.streaming.kinesis.consumer
        }
        'firehose' {
            & $python -m src.streaming.firehose.delivery setup --buffer-seconds 60 --buffer-mb 1
            if ($LASTEXITCODE -ne 0) { throw "Firehose setup failed" }
            & $python -m src.streaming.kinesis.producer --limit $Limit
            Write-Host 'Waiting 70 seconds for the Firehose buffer to flush ...' -ForegroundColor DarkGray
            Start-Sleep -Seconds 70
            & $python -m src.streaming.firehose.delivery status
        }
        'kafka' {
            & $python -m src.streaming.kafka.producer --limit $Limit
            if ($LASTEXITCODE -ne 0) { throw "Kafka producer failed" }
            & $python -m src.streaming.kafka.consumer --from-beginning
            if ($LASTEXITCODE -ne 0) { throw "Kafka consumer failed" }
        }
        'spark' {
            docker compose -f $compose --profile spark run --rm glue-spark "python3 src/streaming/spark/clickstream_windows.py 15 30"
            if ($LASTEXITCODE -ne 0) { throw "Spark streaming job failed" }
        }
        'down' {
            docker compose -f $compose --profile streaming down
        }
    }
}
finally {
    Pop-Location
}
