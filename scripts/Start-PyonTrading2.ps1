$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) { throw 'Setup has not completed. Run .\setup.ps1 first.' }
& .\.venv\Scripts\python.exe scripts\launch.py @args
if ($LASTEXITCODE -ne 0) { throw 'PyonTrading launch failed. See logs\launcher.log and logs\server-error.log.' }

