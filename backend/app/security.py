from __future__ import annotations
import hashlib, hmac, json, os, secrets, time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import HTTPException, Request

ROLE_LEVELS = {"viewer": 10, "analyst": 20, "operator": 30, "admin": 40}
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)

def _secret() -> bytes:
    value = os.getenv("AUTH_TOKEN_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("AUTH_TOKEN_SECRET must contain at least 32 characters.")
    return value.encode("utf-8")

def security_enabled() -> bool:
    return os.getenv("SECURITY_ENFORCE_AUTH", "false").strip().lower() in {"1", "true", "yes", "on"}

def production_mode() -> bool:
    return os.getenv("APP_ENV", "development").strip().lower() == "production"

def validate_security_configuration() -> None:
    if production_mode():
        _secret()
        required = ("AUTH_ADMIN_USERNAME", "AUTH_ADMIN_PASSWORD", "AUTH_PASSWORD_SALT", "API_KEY_SHA256", "CORS_ORIGINS")
        missing = [name for name in required if not os.getenv(name)]
        if missing:
            raise RuntimeError("Missing production security configuration: " + ", ".join(missing))
        if not security_enabled():
            raise RuntimeError("Production requires SECURITY_ENFORCE_AUTH=true.")
        if "*" in [item.strip() for item in os.getenv("CORS_ORIGINS", "").split(",")]:
            raise RuntimeError("Wildcard CORS origins are forbidden in production.")

def _b64(data: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _unb64(value: str) -> bytes:
    import base64
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

def issue_token(subject: str, role: str, ttl_minutes: int = 30) -> str:
    if role not in ROLE_LEVELS:
        raise ValueError("Unknown role.")
    now = int(time.time())
    header = _b64(json.dumps({"alg":"HS256","typ":"JWT"}, separators=(",",":")).encode())
    payload = _b64(json.dumps({"sub":subject,"role":role,"iat":now,"exp":now+max(1,min(int(ttl_minutes),480))*60,"iss":"gold-ai-trading"},separators=(",",":")).encode())
    data = (header + "." + payload).encode()
    signature = _b64(hmac.new(_secret(), data, hashlib.sha256).digest())
    return header + "." + payload + "." + signature

def verify_token(token: str) -> dict[str, Any]:
    try:
        header, payload, signature = token.split(".")
        expected = _b64(hmac.new(_secret(), (header+"."+payload).encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Signature mismatch")
        head, claims = json.loads(_unb64(header)), json.loads(_unb64(payload))
        if head.get("alg") != "HS256" or claims.get("iss") != "gold-ai-trading":
            raise ValueError("Invalid token")
        if int(claims.get("exp",0)) <= int(time.time()) or claims.get("role") not in ROLE_LEVELS or not claims.get("sub"):
            raise ValueError("Expired or invalid claims")
        return claims
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token.") from exc

def _password_matches(password: str) -> bool:
    configured = os.getenv("AUTH_ADMIN_PASSWORD", "")
    if not configured:
        return False
    salt = os.getenv("AUTH_PASSWORD_SALT", "replace-this-password-salt").encode()
    supplied = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240000)
    expected = hashlib.pbkdf2_hmac("sha256", configured.encode(), salt, 240000)
    return hmac.compare_digest(supplied, expected)

def authenticate_password(username: str, password: str) -> str:
    expected = os.getenv("AUTH_ADMIN_USERNAME", "")
    if not expected or not hmac.compare_digest(username, expected) or not _password_matches(password):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    return issue_token(username, "admin")

def authenticate_api_key(value: str) -> dict[str,str] | None:
    expected = os.getenv("API_KEY_SHA256", "").strip().lower()
    if not expected:
        return None
    actual = hashlib.sha256(value.encode()).hexdigest()
    if hmac.compare_digest(actual, expected):
        role = os.getenv("API_KEY_ROLE", "operator")
        if role in ROLE_LEVELS:
            return {"sub":"service-api-key","role":role}
    return None

def request_identity(request: Request) -> dict[str,Any]:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return verify_token(authorization[7:].strip())
    key = request.headers.get("x-api-key", "")
    identity = authenticate_api_key(key) if key else None
    if identity:
        return identity
    raise HTTPException(status_code=401, detail="Authentication required.")

def enforce_role(request: Request, minimum_role: str = "viewer") -> dict[str,Any]:
    identity = request_identity(request)
    if ROLE_LEVELS.get(str(identity.get("role")),0) < ROLE_LEVELS[minimum_role]:
        raise HTTPException(status_code=403, detail="Insufficient role permissions.")
    return identity

def enforce_rate_limit(request: Request) -> None:
    limit = max(10, int(os.getenv("RATE_LIMIT_PER_MINUTE","120")))
    host = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _RATE_BUCKETS[host]
    while bucket and now-bucket[0] >= 60:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Retry shortly.")
    bucket.append(now)

def write_audit_event(request: Request, status_code: int, identity: dict[str,Any] | None = None) -> None:
    target = os.getenv("SECURITY_AUDIT_LOG","").strip()
    if not target:
        return
    event = {"timestamp":datetime.now(timezone.utc).isoformat(),"subject":(identity or {}).get("sub","anonymous"),
      "role":(identity or {}).get("role","anonymous"),"method":request.method,"path":request.url.path,
      "status_code":int(status_code),"client":request.client.host if request.client else None,
      "request_id":request.headers.get("x-request-id","")[:100]}
    path = Path(target)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a",encoding="utf-8") as stream:
        stream.write(json.dumps(event,separators=(",",":"))+"\n")

def clear_rate_limit_state() -> None:
    _RATE_BUCKETS.clear()
