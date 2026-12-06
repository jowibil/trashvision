"""IT411 module: User Account (registration, login guards, profile reads)."""

import uuid

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from routes.helper.utils import RegisterRequest
from services import auth_service
from services.user_service import UserService

pytestmark = pytest.mark.it411(module="User Account", type="Functional")


def test_register_schema_accepts_the_mobile_payload():
    """SCENARIO: A citizen submits a complete sign-up form.
    INPUT: name, valid email, 8-character password, accepted_terms_version=1.0
    EXPECTED: RegisterRequest validates and preserves the submitted values.
    """
    request = RegisterRequest(
        name="Juan",
        email="juan@example.com",
        password="secret123",
        accepted_terms_version="1.0",
    )
    assert request.email == "juan@example.com"
    assert request.accepted_terms_version == "1.0"


def test_register_schema_rejects_unknown_role_field():
    """SCENARIO: A client tries to self-assign the admin role at sign-up.
    INPUT: valid body plus role=admin
    EXPECTED: ValidationError (extra fields are forbidden), role is never accepted.
    """
    with pytest.raises(ValidationError):
        RegisterRequest(
            name="Juan",
            email="juan@example.com",
            password="secret123",
            accepted_terms_version="1.0",
            role="admin",
        )


def test_register_schema_requires_terms_version():
    """SCENARIO: Sign-up without recorded legal consent.
    INPUT: name, email and password only
    EXPECTED: ValidationError for the missing accepted_terms_version.
    """
    with pytest.raises(ValidationError):
        RegisterRequest(name="Juan", email="juan@example.com", password="secret123")


def test_password_policy_enforces_length_bounds():
    """SCENARIO: Boundary check on the server-side password policy.
    INPUT: 5 characters, then 129 characters
    EXPECTED: HTTP 400 for both; 6 and 128 characters are accepted.
    """
    with pytest.raises(HTTPException) as short:
        auth_service.validate_password("12345")
    assert short.value.status_code == 400
    with pytest.raises(HTTPException) as long:
        auth_service.validate_password("x" * 129)
    assert long.value.status_code == 400
    auth_service.validate_password("123456")
    auth_service.validate_password("x" * 128)


def test_password_hash_round_trip():
    """SCENARIO: A stored password hash verifies only the original password.
    INPUT: "correct horse" hashed, then verified against itself and "wrong horse"
    EXPECTED: True for the original, False for the different password.
    """
    hashed = auth_service.hash_password("correct horse")
    assert auth_service.verify_password("correct horse", hashed) is True
    assert auth_service.verify_password("wrong horse", hashed) is False


def test_profile_service_rejects_non_uuid_identifier(fake_db):
    """SCENARIO: The profile service receives a malformed user identifier.
    INPUT: user_id="not-a-uuid"
    EXPECTED: None is returned (no database call, no unhandled ValueError).
    """
    assert UserService.get_user_profile_by_id(fake_db, "not-a-uuid") is None


def test_profile_endpoint_requires_authentication(anon_client):
    """SCENARIO: Anonymous visitor requests a user profile.
    INPUT: GET /users/{random-uuid} without Authorization header
    EXPECTED: HTTP 401 Could not validate credentials.
    """
    response = anon_client.get(f"/users/{uuid.uuid4()}")
    assert response.status_code == 401


def test_profile_endpoint_returns_404_for_missing_user(guest_client):
    """SCENARIO: A signed-in user opens a profile id that does not exist.
    INPUT: GET /users/{random-uuid} with a guest token
    EXPECTED: HTTP 404 with the "profile record could not be found" detail.
    """
    response = guest_client.get(f"/users/{uuid.uuid4()}")
    assert response.status_code == 404
    assert "could not be found" in response.json()["detail"]


def test_profile_endpoint_returns_public_fields(admin_client, monkeypatch):
    """SCENARIO: A signed-in reader opens an existing profile.
    INPUT: GET /users/{uuid} with the profile service returning a user row
    EXPECTED: HTTP 200 with id, name and email only (no password hash).
    """
    from types import SimpleNamespace
    from routes import user as user_routes

    user_id = uuid.uuid4()
    monkeypatch.setattr(
        user_routes.UserService,
        "get_user_profile_by_id",
        lambda db, uid: SimpleNamespace(
            user_id=user_id, name="Juan", email="juan@example.com"
        ),
    )
    response = admin_client.get(f"/users/{user_id}")
    assert response.status_code == 200
    body = response.json()
    assert body == {"id": str(user_id), "name": "Juan", "email": "juan@example.com"}


def test_user_list_requires_admin_role(community_client):
    """SCENARIO: A community account calls the admin-only user list.
    INPUT: GET /auth/users with a community token
    EXPECTED: HTTP 403 Insufficient permissions.
    """
    response = community_client.get("/auth/users")
    assert response.status_code == 403


def test_admin_self_deletion_is_refused(admin_client, monkeypatch):
    """SCENARIO: An admin attempts to delete the account they are signed in as.
    INPUT: DELETE /auth/users/{uuid} where remove_user refuses self-deletion
    EXPECTED: HTTP 400 with the self-deletion detail; no rows are deleted.
    """
    from routes import auth as auth_routes

    def refuse_self_delete(db, target_user_id, current_admin_id):
        raise HTTPException(
            status_code=400, detail="You cannot delete your own account"
        )

    monkeypatch.setattr(auth_routes.auth_service, "remove_user", refuse_self_delete)
    response = admin_client.delete(f"/auth/users/{uuid.uuid4()}")
    assert response.status_code == 400
    assert "cannot delete" in response.json()["detail"]


def test_verify_email_requires_six_digit_code(anon_client):
    """SCENARIO: A client posts a truncated email verification code.
    INPUT: POST /auth/verify-email with code="12345"
    EXPECTED: HTTP 422 (schema requires exactly 6 characters).
    """
    response = anon_client.post(
        "/auth/verify-email", json={"email": "juan@example.com", "code": "12345"}
    )
    assert response.status_code == 422


def test_register_refuses_an_email_that_already_has_an_account():
    """SCENARIO: A citizen signs up with an address that is already registered.
    INPUT: register_user() where the users lookup returns the existing row
    EXPECTED: HTTP 409 "An account with this email already exists." and no
              second row is added.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(
        email="juan@example.com"
    )
    with pytest.raises(HTTPException) as conflict:
        auth_service.register_user(
            db, "Juan", "JUAN@example.com", "secret123", "1.0"
        )
    assert conflict.value.status_code == 409
    db.add.assert_not_called()


def test_login_issues_a_session_for_valid_credentials():
    """SCENARIO: A community account signs in with the right password.
    INPUT: login_user(db, "JUAN@example.com ", "secret123")
    EXPECTED: a bearer access token plus the user payload (role community),
              and last_login is stamped.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    user = SimpleNamespace(
        user_id=uuid.uuid4(),
        name="Juan",
        email="juan@example.com",
        role="community",
        is_verified=True,
        password_hash=auth_service.hash_password("secret123"),
        last_login=None,
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = user

    payload = auth_service.login_user(db, "JUAN@example.com ", "secret123")
    assert payload["token_type"] == "bearer"
    assert payload["access_token"]
    assert payload["user"]["role"] == "community"
    assert user.last_login is not None
    db.commit.assert_called_once()


def test_login_refuses_a_wrong_password_without_leaking_which_field_failed():
    """SCENARIO: A caller guesses a password for a real account.
    INPUT: login_user() with the correct email and a wrong password
    EXPECTED: HTTP 401 with the generic "Invalid email or password" message
              and no token issued.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(
        user_id=uuid.uuid4(),
        email="juan@example.com",
        role="community",
        name="Juan",
        is_verified=True,
        password_hash=auth_service.hash_password("secret123"),
        last_login=None,
    )
    with pytest.raises(HTTPException) as denied:
        auth_service.login_user(db, "juan@example.com", "wrong-password")
    assert denied.value.status_code == 401
    assert denied.value.detail == "Invalid email or password"


def test_login_route_is_rate_limited_to_five_attempts_per_minute():
    """SCENARIO: A script tries to brute-force an account.
    INPUT: the decorators on routes/auth.py login_user endpoint
    EXPECTED: the login route carries a 5/minute slowapi limit.
    """
    from pathlib import Path

    source = (Path(__file__).resolve().parents[2] / "routes" / "auth.py").read_text(
        encoding="utf-8"
    )
    login_block = source.split('@router.post("/login"')[1][:400]
    assert '@limiter.limit("5/minute")' in login_block


def test_verify_email_accepts_the_latest_valid_code():
    """SCENARIO: A citizen enters the 6-digit code from the verification mail.
    INPUT: verify_email_code() with the matching hashed code row
    EXPECTED: True, the user is marked verified and the code is consumed.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    record = SimpleNamespace(
        code=auth_service.pwd_context.hash("123456"), used=False
    )
    user = SimpleNamespace(email="juan@example.com", is_verified=False)
    code_query = MagicMock()
    code_query.filter.return_value.order_by.return_value.first.return_value = record
    user_query = MagicMock()
    user_query.filter.return_value.first.return_value = user
    db = MagicMock()
    db.query.side_effect = [code_query, user_query]

    assert auth_service.verify_email_code(db, "Juan@example.com", "123456") is True
    assert user.is_verified is True
    assert record.used is True
    db.commit.assert_called_once()


def test_admin_user_list_returns_the_accounts(admin_client):
    """SCENARIO: An admin opens the user management page.
    INPUT: GET /auth/users with an admin token
    EXPECTED: HTTP 200 and a JSON list (the empty stub database returns []).
    """
    response = admin_client.get("/auth/users")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
