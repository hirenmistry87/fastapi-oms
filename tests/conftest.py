import os

# Must be set before the app is imported (settings are cached on first use).
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "100000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db, make_engine  # noqa: E402
from app.main import app, create_app  # noqa: E402
from app.models import Role, User  # noqa: E402

API = "/api/v1"
CUSTOMER_PW = "Passw0rd-long"
ADMIN_PW = "Adm1n-password"


@pytest.fixture()
def session_factory():
    engine = make_engine("sqlite://", poolclass=StaticPool)  # one shared in-memory DB
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


def _override_db(session_factory):
    def _get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    return _get_db


@pytest.fixture()
def client(session_factory):
    app.dependency_overrides[get_db] = _override_db(session_factory)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def fresh_client(session_factory):
    """A brand-new app instance (fresh rate-limiter state) for rate-limit tests."""
    fresh = create_app()
    fresh.dependency_overrides[get_db] = _override_db(session_factory)
    with TestClient(fresh) as c:
        yield c


def login(client: TestClient, email: str, password: str) -> dict:
    r = client.post(f"{API}/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_customer(client: TestClient, email: str) -> dict:
    r = client.post(
        f"{API}/auth/register",
        json={"email": email, "full_name": "Test User", "password": CUSTOMER_PW},
    )
    assert r.status_code == 201, r.text
    return login(client, email, CUSTOMER_PW)


@pytest.fixture()
def customer_headers(client):
    return make_customer(client, "alice@example.com")


@pytest.fixture()
def other_customer_headers(client):
    return make_customer(client, "bob@example.com")


@pytest.fixture()
def admin_headers(client, session_factory):
    with session_factory() as db:
        db.add(
            User(
                email="admin@example.com",
                full_name="Admin",
                hashed_password=hash_password(ADMIN_PW),
                role=Role.ADMIN,
            )
        )
        db.commit()
    return login(client, "admin@example.com", ADMIN_PW)


@pytest.fixture()
def product(client, admin_headers):
    r = client.post(
        f"{API}/products",
        headers=admin_headers,
        json={"sku": "KB-001", "name": "Keyboard", "price_cents": 1000, "stock": 10},
    )
    assert r.status_code == 201, r.text
    return r.json()
