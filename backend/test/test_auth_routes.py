"""Route-level tests for the sign-up contract (no database).

A throwaway FastAPI app mounts only the auth router, overrides `get_db` and
monkeypatches the service calls, so the real request schemas, rate-limit
decorators and `response_model` are exercised without connecting to the
project's configured database.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from database import get_db
from dependency import limiter
from routes import auth as auth_routes

SESSION = {
    "access_token": "token-123",
    "token_type": "bearer",
    "user": {
        "user_id": "11111111-1111-1111-1111-111111111111",
        "name": "Juan",
        "email": "juan@example.com",
        "role": "community",
        "is_verified": False,
    },
}

VALID_BODY = {
    "name": "Juan",
    "email": "juan@example.com",
    "password": "secret123",
    "accepted_terms_version": "1.0",
}


@pytest.fixture
def captured():
    return {}


@pytest.fixture
def client(monkeypatch, captured):
    def fake_register(
        db, name, email, password, accepted_terms_version, role="community"
    ):
        captured.update(
            name=name,
            email=email,
            password=password,
            accepted_terms_version=accepted_terms_version,
            role=role,
        )
        return SESSION

    monkeypatch.setattr(auth_routes, "register_user", fake_register)
    monkeypatch.setattr(auth_routes, "_queue_verification_code", lambda *a, **k: None)
    monkeypatch.setattr(
        auth_routes.auth_service, "verify_email_code", lambda db, email, code: True
    )
    # Otherwise this suite trips the real 3/minute register limit on itself.
    monkeypatch.setattr(limiter, "enabled", False)

    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(auth_routes.router, prefix="/auth")
    app.dependency_overrides[get_db] = lambda: None

    with TestClient(app) as test_client:
        yield test_client


def test_register_returns_a_login_session(client):
    response = client.post("/auth/register", json=VALID_BODY)

    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] == "token-123"
    assert body["token_type"] == "bearer"
    # The old response had no token and no email; both are needed now.
    assert body["user"]["email"] == "juan@example.com"
    assert body["user"]["is_verified"] is False


def test_register_forwards_consent_and_forces_the_community_role(client, captured):
    client.post("/auth/register", json=VALID_BODY)

    assert captured["accepted_terms_version"] == "1.0"
    assert captured["role"] == "community"
    # Passwords reach the service untrimmed.
    assert captured["password"] == "secret123"


def test_register_rejects_the_obsolete_role_field(client):
    response = client.post("/auth/register", json={**VALID_BODY, "role": "admin"})

    assert response.status_code == 422


def test_register_requires_a_terms_version(client):
    body = dict(VALID_BODY)
    body.pop("accepted_terms_version")

    response = client.post("/auth/register", json=body)

    assert response.status_code == 422


def test_register_rejects_an_over_long_password(client):
    response = client.post("/auth/register", json={**VALID_BODY, "password": "x" * 129})

    assert response.status_code == 422


def test_verify_email_accepts_a_six_digit_code(client):
    response = client.post(
        "/auth/verify-email", json={"email": "juan@example.com", "code": "123456"}
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Email verified"


def test_verify_email_rejects_a_short_code(client):
    response = client.post(
        "/auth/verify-email", json={"email": "juan@example.com", "code": "12345"}
    )

    assert response.status_code == 422
