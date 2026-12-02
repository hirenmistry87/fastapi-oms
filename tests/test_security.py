from app.core.config import get_settings
from tests.conftest import API


def test_security_headers_and_request_id(client):
    r = client.get("/health", headers={"X-Request-ID": "trace-1234567890"})
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Request-ID"] == "trace-1234567890"


def test_unsafe_request_id_is_replaced(client):
    r = client.get("/health", headers={"X-Request-ID": "bad id with spaces\t"})
    assert r.headers["X-Request-ID"] != "bad id with spaces\t"
    assert len(r.headers["X-Request-ID"]) == 32


def test_login_is_rate_limited(fresh_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_rate_limit_per_minute", 3)
    data = {"username": "nobody@example.com", "password": "wrong-pass-1"}
    codes = [fresh_client.post(f"{API}/auth/login", data=data).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_oversized_body_rejected(client):
    r = client.post(
        f"{API}/auth/login",
        content=b"x" * (get_settings().max_request_body_bytes + 1),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    assert r.status_code == 413


def test_cors_only_allows_configured_origins(client):
    ok = client.options(
        f"{API}/products",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    bad = client.options(
        f"{API}/products",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in bad.headers
