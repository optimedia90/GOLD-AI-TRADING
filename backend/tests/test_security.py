import hashlib
import json

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from fastapi.testclient import TestClient

from app.main import app

from app import security


def request(path="/api/v1/test", method="GET", headers=None):
    scope = {"type":"http","http_version":"1.1","method":method,"scheme":"http",
             "path":path,"raw_path":path.encode(),"query_string":b"",
             "headers":[(k.lower().encode(),v.encode()) for k,v in (headers or {}).items()],
             "server":("testserver",80),"client":("127.0.0.1",1234),"root_path":""}
    return Request(scope)


def test_signed_token_round_trip_and_tamper_rejection(monkeypatch):
    monkeypatch.setenv("AUTH_TOKEN_SECRET","x"*48)
    token = security.issue_token("operator-1","operator",10)
    assert security.verify_token(token)["role"] == "operator"
    with pytest.raises(HTTPException) as error:
        security.verify_token(token[:-1] + ("A" if token[-1] != "A" else "B"))
    assert error.value.status_code == 401


def test_role_based_access_rejects_viewer_for_operator(monkeypatch):
    monkeypatch.setenv("AUTH_TOKEN_SECRET","x"*48)
    token = security.issue_token("viewer-1","viewer")
    req = request(headers={"Authorization":"Bearer "+token})
    with pytest.raises(HTTPException) as error:
        security.enforce_role(req,"operator")
    assert error.value.status_code == 403


def test_api_key_is_compared_as_sha256_digest(monkeypatch):
    key = "a-long-service-key-for-tests"
    monkeypatch.setenv("API_KEY_SHA256",hashlib.sha256(key.encode()).hexdigest())
    assert security.authenticate_api_key(key)["role"] == "operator"
    assert security.authenticate_api_key("wrong-key") is None


def test_password_login_issues_admin_token(monkeypatch):
    monkeypatch.setenv("AUTH_TOKEN_SECRET","x"*48)
    monkeypatch.setenv("AUTH_ADMIN_USERNAME","admin")
    monkeypatch.setenv("AUTH_ADMIN_PASSWORD","test-password")
    token = security.authenticate_password("admin","test-password")
    assert security.verify_token(token)["role"] == "admin"
    with pytest.raises(HTTPException):
        security.authenticate_password("admin","wrong")


def test_production_configuration_fails_closed_without_secrets(monkeypatch):
    monkeypatch.setenv("APP_ENV","production")
    monkeypatch.setenv("SECURITY_ENFORCE_AUTH","true")
    for key in ("AUTH_TOKEN_SECRET","AUTH_ADMIN_USERNAME","AUTH_ADMIN_PASSWORD","API_KEY_SHA256","CORS_ORIGINS"):
        monkeypatch.delenv(key,raising=False)
    with pytest.raises(RuntimeError):
        security.validate_security_configuration()


def test_rate_limit_blocks_requests_after_configured_threshold(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE","10")
    security.clear_rate_limit_state()
    req = request()
    for _ in range(10):
        security.enforce_rate_limit(req)
    with pytest.raises(HTTPException) as error:
        security.enforce_rate_limit(req)
    assert error.value.status_code == 429
    security.clear_rate_limit_state()


def test_audit_log_excludes_credentials_and_records_identity(monkeypatch,tmp_path):
    target = tmp_path / "audit.jsonl"
    monkeypatch.setenv("SECURITY_AUDIT_LOG",str(target))
    req = request(method="POST",headers={"Authorization":"Bearer never-log-this"})
    security.write_audit_event(req,200,{"sub":"qa-user","role":"admin"})
    record = json.loads(target.read_text(encoding="utf-8"))
    assert record["subject"] == "qa-user"
    assert record["method"] == "POST"
    assert "never-log-this" not in target.read_text(encoding="utf-8")


def test_api_auth_middleware_protects_versioned_routes_but_keeps_health_public(monkeypatch):
    monkeypatch.setenv("SECURITY_ENFORCE_AUTH","true")
    monkeypatch.setenv("AUTH_TOKEN_SECRET","z"*48)
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/system/status").status_code == 401
    token = security.issue_token("read-only-user","viewer")
    response = client.get("/api/v1/system/status",headers={"Authorization":"Bearer "+token})
    assert response.status_code == 200


def test_api_auth_middleware_requires_operator_for_write_routes(monkeypatch):
    monkeypatch.setenv("SECURITY_ENFORCE_AUTH","true")
    monkeypatch.setenv("AUTH_TOKEN_SECRET","z"*48)
    client = TestClient(app)
    token = security.issue_token("read-only-user","viewer")
    response = client.post("/api/v1/phase15/historical/validate",
                           headers={"Authorization":"Bearer "+token},json={"candles":[]})
    assert response.status_code == 403
