$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Python virtual environment creation failed." }
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
Write-Host ""
Write-Host "ResultPro AI: http://127.0.0.1:8769" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop the server."
& $python -m uvicorn app:app --host 127.0.0.1 --port 8769
