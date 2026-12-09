"""ENF-03, ENF-13 : en-têtes de sécurité, santé, journaux sans renseignements personnels."""

import json
import logging

from app.core.logging import JsonFormatter, mask_pii, request_id_var

API = "/api/v1"


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get(f"{API}/health").json()["status"] == "ok"


def test_security_headers(client):
    r = client.get(f"{API}/stores")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["referrer-policy"]
    assert r.headers["x-request-id"]


def test_cors_only_known_origins(client):
    ok = client.options(
        f"{API}/stores", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    evil = client.options(
        f"{API}/stores", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" not in evil.headers


def test_validation_errors_are_uniform(client):
    r = client.post(f"{API}/auth/login", json={"email": "pas-un-courriel"})
    assert r.status_code == 422 and r.json()["code"] == "validation_error"


def test_logs_are_json_and_masked():
    rec = logging.LogRecord(
        "ql",
        logging.INFO,
        __file__,
        1,
        "login julie.roy@exemple.ca tel 514-555-1234 carte 4242 4242 4242 4242 Bearer abc.def",
        None,
        None,
    )
    token = request_id_var.set("req-123")
    out = json.loads(JsonFormatter().format(rec))
    request_id_var.reset(token)
    assert out["request_id"] == "req-123"
    for secret in ("julie.roy@exemple.ca", "514-555-1234", "4242 4242", "abc.def"):
        assert secret not in out["msg"]


def test_mask_pii():
    assert mask_pii("écrire à a@b.ca") == "écrire à [COURRIEL]"


def test_openapi_available(client):
    spec = client.get("/openapi.json").json()
    assert "/api/v1/checkout" in spec["paths"] and "/api/v1/staff/pickups/validate" in spec["paths"]
