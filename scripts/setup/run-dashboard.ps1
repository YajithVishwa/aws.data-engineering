# Starts the Streamlit dashboard on http://localhost:8501.
# Usage:  .\scripts\setup\run-dashboard.ps1 [-Port 8501]
param([int]$Port = 8501)
. "$PSScriptRoot\..\utils\Load-ProjectEnv.ps1"

$streamlit = Join-Path $ProjectRoot '.venv\Scripts\streamlit.exe'
if (-not (Test-Path $streamlit)) { throw "streamlit not installed. Run: .\.venv\Scripts\pip install -r requirements.txt" }

$env:PYTHONPATH = $ProjectRoot
Push-Location $ProjectRoot
try {
    & $streamlit run (Join-Path $ProjectRoot 'src\analytics\dashboard_streamlit\app.py') --server.port $Port --server.headless true
}
finally {
    Pop-Location
}
