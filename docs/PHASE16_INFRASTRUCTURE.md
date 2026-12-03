# Phase 16.2 — Infrastructure

## Database backup and restore verification
Run from backend:
- python scripts/backup_databases.py backup
- python scripts/backup_databases.py verify-restore data/backups/<backup-file>.db

Backups use SQLite's online backup API for the signal-history/journal database and Phase 15 shadow database. Missing databases are reported as skipped. Restore verification copies the backup into an isolated temporary database and runs SQLite integrity_check; it never overwrites a live database. Store backups on separate encrypted storage and define retention outside the application.

## Structured logs and error monitoring
Application logs are JSON lines on stdout/stderr with timestamp, severity, logger and message. Request telemetry excludes query strings and request bodies. Unexpected API errors return a generic response. External alert delivery is not configured; ERROR_WEBHOOK_URL is reserved for future integration and does not send alerts.

## Performance and health
- /health: process liveness.
- /health/ready: database readiness.
- /api/v1/system/metrics: rolling last-500-request latency/status metrics.
- /api/v1/system/status: service dependency snapshot.
- /api/v1/phase15/stability: Phase 15 database integrity and market-data connection state.

Metrics are process-local and reset on restart. They are not a replacement for Prometheus/Grafana or external APM.

## Deployment
Windows local runner: powershell -ExecutionPolicy Bypass -File scripts/run_backend.ps1 from backend. It installs requirements and binds to localhost only. Do not expose Uvicorn directly to the public internet. Production needs a process supervisor, TLS reverse proxy, secret manager, persistent encrypted storage, scheduled backups and tested restores. MT5 requires a supported Windows host with MT5 installed and logged in.

No broker order execution is added. Backup files contain sensitive trading/journal data; restrict access and never commit them.
