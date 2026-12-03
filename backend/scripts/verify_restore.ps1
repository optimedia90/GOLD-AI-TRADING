param([Parameter(Mandatory=$true)][string]$BackupFile)
$ErrorActionPreference = "Stop"
$BackendRoot = Split-Path -Parent $PSScriptRoot
Set-Location $BackendRoot
& ".venv\Scripts\python.exe" scripts/backup_databases.py verify-restore $BackupFile
if ($LASTEXITCODE -ne 0) { throw "Restore verification failed." }
