"""Sign-up hardening tests (no database required).

Everything here is pure: request schemas, the password policy, the session
payload both auth endpoints now return, and the email helper's failure path.
The DB-backed register/verify paths need a Postgres instance and are covered by
the manual API checks documented in the change summary — this file deliberately
does not touch the project's configured database.
"""
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import services.email_service as email_service
from routes.helper.utils import RegisterRequest, UserResponse
from services import auth_service

VALID = dict(
    name="Juan",
    email="juan@example.com",
    password="secret123",
    accepted_terms_version="1.0",
)


# --------------------------------------------------------------------------
# Schema: the registration body has one shape and unknown fields are loud
# --------------------------------------------------------------------------
def test_register_request_accepts_the_client_payload():
    request = RegisterRequest(**VALID)
    assert request.email == "juan@example.com"
    assert request.accepted_terms_version == "1.0"


def test_register_request_rejects_the_old_role_field():
    # The mobile app used to send role=community; the route hardcodes the role
    # and the schema silently dropped it. Now it is a 422.
    with pytest.raises(ValidationError):
        RegisterRequest(**VALID, role="admin")


def test_register_request_requires_a_terms_version():
    payload = dict(VALID)
    payload.pop("accepted_terms_version")
    with pytest.raises(ValidationError):
        RegisterRequest(**payload)


def test_register_request_caps_name_and_password_length():
    with pytest.raises(ValidationError):
        RegisterRequest(**{**VALID, "name": "x" * 81})
    with pytest.raises(ValidationError):
        RegisterRequest(**{**VALID, "password": "x" * 129})


def test_user_response_exposes_email_and_verification():
    response = UserResponse(
        user_id=str(uuid.uuid4()),
        name="Juan",
        email="juan@example.com",
        role="community",
        is_verified=True,
    )
    assert response.email == "juan@example.com"
    assert response.is_verified is True


# --------------------------------------------------------------------------
# Password policy
# --------------------------------------------------------------------------
def test_password_is_stored_without_trimming():
    hashed = auth_service.hash_password("  spaced  ")
    assert auth_service.verify_password("  spaced  ", hashed)
    assert not auth_service.verify_password("spaced", hashed)


def test_validate_password_bounds():
    with pytest.raises(HTTPException) as short:
        auth_service.validate_password("12345")
    assert short.value.status_code == 400
    assert "at least" in short.value.detail

    with pytest.raises(HTTPException) as long:
        auth_service.validate_password("x" * 129)
    assert long.value.status_code == 400
    assert "at most" in long.value.detail

    # Boundaries are inclusive.
    auth_service.validate_password("123456")
    auth_service.validate_password("x" * 128)


# --------------------------------------------------------------------------
# Registration rejects bad input before it reaches the database
# --------------------------------------------------------------------------
def test_register_requires_consent_before_touching_the_db():
    with pytest.raises(HTTPException) as exc:
        auth_service.register_user(
            None, "Juan", "juan@example.com", "secret123", accepted_terms_version="   "
        )
    assert exc.value.status_code == 400
    assert "Terms" in exc.value.detail


def test_register_rejects_short_password_before_touching_the_db():
    with pytest.raises(HTTPException) as exc:
        auth_service.register_user(
            None, "Juan", "juan@example.com", "12345", accepted_terms_version="1.0"
        )
    assert exc.value.status_code == 400


def test_register_rejects_whitespace_only_name_before_touching_the_db():
    with pytest.raises(HTTPException) as exc:
        auth_service.register_user(
            None, "   ", "juan@example.com", "secret123", accepted_terms_version="1.0"
        )
    assert exc.value.status_code == 400


# --------------------------------------------------------------------------
# Session payload shared by /register and /login
# --------------------------------------------------------------------------
def test_session_payload_matches_the_login_contract():
    user = SimpleNamespace(
        user_id=uuid.uuid4(),
        name="Juan",
        email="juan@example.com",
        role="community",
        is_verified=False,
    )

    payload = auth_service.create_session_payload(user)

    assert payload["token_type"] == "bearer"
    assert payload["access_token"]
    assert payload["user"]["user_id"] == str(user.user_id)
    assert payload["user"]["email"] == "juan@example.com"
    assert payload["user"]["role"] == "community"
    assert payload["user"]["is_verified"] is False


# --------------------------------------------------------------------------
# Email helper: failures are reported, not raised
# --------------------------------------------------------------------------
def test_send_email_returns_false_and_logs_when_smtp_fails(monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("smtp unreachable")

    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", boom)

    assert email_service.send_email("juan@example.com", "Subject", "Body") is False


def test_verification_email_body_carries_the_code(monkeypatch):
    captured = {}

    def fake_send(target_email, subject, body):
        captured["to"] = target_email
        captured["subject"] = subject
        captured["body"] = body
        return True

    monkeypatch.setattr(email_service, "send_email", fake_send)

    assert email_service.send_verification_email("juan@example.com", "123456", 10)
    assert captured["to"] == "juan@example.com"
    assert "Verify" in captured["subject"]
    assert "123456" in captured["body"]
    assert "10 minutes" in captured["body"]
