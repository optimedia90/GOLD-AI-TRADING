$ErrorActionPreference = "Stop"
$BackendRoot = Split-Path -Parent $PSScriptRoot
Set-Location $BackendRoot
& ".venv\Scripts\python.exe" scripts/backup_databases.py backup
if ($LASTEXITCODE -ne 0) { throw "Database backup failed." }
