from app.core.security import create_token
from tests.conftest import API, CUSTOMER_PW


def test_register_login_and_me(client):
    r = client.post(
        f"{API}/auth/register",
        json={"email": "Alice@Example.com", "full_name": "Alice", "password": CUSTOMER_PW},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "alice@example.com"  # normalised
    assert body["role"] == "customer"  # self-registration can never create admins
    assert "password" not in body and "hashed_password" not in body

    tok = client.post(f"{API}/auth/login", data={"username": "alice@example.com", "password": CUSTOMER_PW})
    assert tok.status_code == 200
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tok.json()['access_token']}"})
    assert me.json()["email"] == "alice@example.com"


def test_duplicate_email_conflict(client, customer_headers):
    r = client.post(
        f"{API}/auth/register",
        json={"email": "alice@example.com", "full_name": "A", "password": CUSTOMER_PW},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "email_taken"


def test_weak_password_rejected(client):
    r = client.post(
        f"{API}/auth/register",
        json={"email": "x@example.com", "full_name": "X", "password": "onlyletterspassword"},
    )
    assert r.status_code == 422


def test_login_errors_do_not_reveal_which_part_was_wrong(client, customer_headers):
    wrong_pw = client.post(f"{API}/auth/login", data={"username": "alice@example.com", "password": "nope-nope-1"})
    no_user = client.post(f"{API}/auth/login", data={"username": "ghost@example.com", "password": "nope-nope-1"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json()["detail"] == no_user.json()["detail"]


def test_protected_route_needs_token(client):
    assert client.get(f"{API}/orders").status_code == 401
    assert client.get(f"{API}/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_flow_and_token_type_separation(client):
    client.post(
        f"{API}/auth/register",
        json={"email": "a@example.com", "full_name": "A", "password": CUSTOMER_PW},
    )
    tok = client.post(f"{API}/auth/login", data={"username": "a@example.com", "password": CUSTOMER_PW}).json()

    ok = client.post(f"{API}/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert ok.status_code == 200

    # An access token must not work as a refresh token, and vice versa.
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": tok["access_token"]}).status_code == 401
    assert (
        client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tok['refresh_token']}"}).status_code == 401
    )


def test_token_signed_with_wrong_key_is_rejected(client, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "secret_key", "another-secret-key-that-is-long-enough-123")
    forged = create_token(1, "access")
    monkeypatch.undo()
    r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401
