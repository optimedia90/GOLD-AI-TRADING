# Phase 16.1 — Security

## Implemented controls

- Short-lived HS256 signed bearer tokens (30 minutes by default, capped at 8 hours).
- Admin credential exchange at `POST /api/v1/auth/token`; send JSON `{"username":"…","password":"…"}`.
- Role hierarchy: viewer, analyst, operator, admin. Read requests require viewer; write requests require operator; destructive HTTP methods require admin.
- Optional service API key via `X-API-Key`. The server stores/compares only the SHA-256 digest configured in `API_KEY_SHA256`.
- Exact-origin CORS allowlist; authorization and API-key headers are explicitly allowed.
- Per-client in-process request rate limit (default 120/minute).
- Security headers, no-store API responses, optional HTTPS-only enforcement.
- JSON-lines audit events without request bodies, query strings, authorization headers or API keys.
- Production startup fails closed when required authentication, secrets, API-key digest, explicit CORS origins or HTTPS enforcement are missing.

## Local development

Authentication enforcement remains disabled by default so the existing localhost dashboard continues to work. To test authentication locally, set the following in the backend process environment (never in Vite variables):

```dotenv
SECURITY_ENFORCE_AUTH=true
AUTH_TOKEN_SECRET=<at-least-32-random-characters>
AUTH_ADMIN_USERNAME=admin
AUTH_ADMIN_PASSWORD=<unique-password-at-least-12-characters>
AUTH_PASSWORD_SALT=<unique-random-salt>
API_KEY_SHA256=<sha256-hex-digest-of-a-long-random-api-key>
API_KEY_ROLE=operator
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
RATE_LIMIT_PER_MINUTE=120
SECURITY_AUDIT_LOG=./data/security-audit.jsonl
HTTPS_ONLY=false
```

Generate secrets using a password manager or a cryptographically secure generator. Example PowerShell commands:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets,hashlib; print(hashlib.sha256(secrets.token_urlsafe(48).encode()).hexdigest())"
```

The second command prints the digest only; separately retain the raw API key in the calling service's secret store.

## Obtain and use a token

```powershell
$body = @{ username = "admin"; password = "YOUR_SECRET" } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/token -ContentType "application/json" -Body $body).access_token
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/auth/me -Headers @{ Authorization = "Bearer $token" }
```

When enforcement is enabled, send `Authorization: Bearer <token>` with protected API requests. Service integrations may instead send `X-API-Key: <raw-key>`; only the SHA-256 digest is stored server-side.

## Production requirements and limitations

- Set `APP_ENV=production`, `SECURITY_ENFORCE_AUTH=true`, `HTTPS_ONLY=true`, a strong `AUTH_TOKEN_SECRET`, administrator credentials, a 64-character `API_KEY_SHA256`, and explicit non-wildcard `CORS_ORIGINS`. Startup will fail if these are missing.
- Terminate TLS at a trusted reverse proxy and configure the proxy to forward HTTPS scheme securely. Do not expose the Uvicorn development server directly to the public internet.
- Put secrets in the deployment platform's secret manager or protected backend environment, not Git, frontend `VITE_*` variables, logs, screenshots or chat.
- The current rate limiter is process-local/in-memory; use a shared Redis/API gateway limiter for multi-worker or multi-instance production.
- Audit logging is opt-in using `SECURITY_AUDIT_LOG`; protect and rotate that file. It is not tamper-proof or a substitute for centralized SIEM.
- Authentication is an API foundation. The React dashboard does not yet include a sign-in/token-refresh UX; enabling enforcement will require the frontend to attach bearer tokens to API calls. Keep enforcement disabled for the current local UI until that integration is completed and tested.
- The API-key mechanism is for trusted service integrations. Do not embed a raw API key in browser code.
- No broker order execution is introduced by this security phase.
