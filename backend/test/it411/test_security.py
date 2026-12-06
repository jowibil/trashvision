"""IT411 module: Security (transport, headers, sessions, authorization).

Transport, header, CORS and id-parsing cases run against the deployed API;
password storage is a read-only query on the production database; session and
role cases exercise the real ``dependency.get_current_user`` code path with a
stub database row.
"""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from jose import jwt

pytestmark = pytest.mark.it411(module="Security", type="Security")


def test_plain_http_is_redirected_to_tls(http, live_base):
    """SCENARIO: A client calls the API over plain HTTP.
    INPUT: GET http://<railway-host>/ (no follow)
    EXPECTED: 301 with a Location on https and the HTTPS origin answering 200.
    """
    response = http.get(live_base.replace("https://", "http://") + "/", timeout=60,
                        allow_redirects=False)
    assert response.status_code in (301, 302, 307, 308)
    assert response.headers["location"].startswith("https://")
    assert http.get(live_base + "/", timeout=60).status_code == 200


def test_security_headers_are_present_on_api_responses(http, live_base):
    """SCENARIO: An auditor inspects the deployed API's response headers.
    INPUT: GET / on the Railway origin
    EXPECTED: CSP with frame-ancestors 'none', X-Frame-Options DENY,
              X-Content-Type-Options nosniff and a Referrer-Policy.
    """
    headers = http.get(live_base + "/", timeout=60).headers
    assert "frame-ancestors 'none'" in headers.get("content-security-policy", "")
    assert headers.get("x-frame-options") == "DENY"
    assert headers.get("x-content-type-options") == "nosniff"
    assert headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_passwords_are_stored_as_argon2_hashes():
    """SCENARIO: The users table is inspected for reversible credentials.
    INPUT: SELECT password_hash FROM users LIMIT 1 (read-only)
    EXPECTED: the stored value is an Argon2id PHC string, never plaintext.
    """
    from sqlalchemy import text

    from database import engine

    with engine.connect() as connection:
        stored = connection.execute(
            text("SELECT password_hash FROM users LIMIT 1")
        ).scalar()
    assert stored, "no user rows to inspect"
    assert stored.startswith("$argon2"), stored[:12]


def test_token_issued_before_a_password_change_is_rejected():
    """SCENARIO: An attacker replays a token from before the victim reset.
    INPUT: a valid HS256 token minted 10 minutes ago, user row with
           password_changed_at = now
    EXPECTED: HTTP 401 Could not validate credentials.
    """
    from config import settings
    from dependency import get_current_user

    issued = datetime.now(timezone.utc) - timedelta(minutes=10)
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "role": "community",
            "iat": int(issued.timestamp()),
            "exp": int((issued + timedelta(days=30)).timestamp()),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    stale_user = SimpleNamespace(
        user_id=uuid.uuid4(),
        role="community",
        password_changed_at=datetime.now(timezone.utc),
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = stale_user

    with pytest.raises(HTTPException) as denied:
        get_current_user(token=token, db=db)
    assert denied.value.status_code == 401


def test_role_is_read_from_the_database_not_the_token():
    """SCENARIO: A demoted admin keeps a 30-day token that still claims admin.
    INPUT: token role=admin, database row role=community
    EXPECTED: get_current_user returns the database role (community), so the
              admin guard denies the request.
    """
    from config import settings
    from dependency import get_current_user

    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "role": "admin",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(days=30)).timestamp()),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    demoted = SimpleNamespace(
        user_id=uuid.uuid4(), role="community", password_changed_at=None
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = demoted

    resolved = get_current_user(token=token, db=db)
    assert resolved.role == "community"


def test_injection_attempts_are_rejected_as_invalid_ids(http, live_base):
    """SCENARIO: A malicious client puts SQL into a path identifier.
    INPUT: GET /flights/areas/1%20OR%201=1/hexbins?month=11&year=2026
    EXPECTED: HTTP 400 invalid UUID, never a 500 or a data leak.
    """
    response = http.get(
        f"{live_base}/flights/areas/1%20OR%201=1/hexbins",
        params={"month": 11, "year": 2026},
        timeout=60,
    )
    assert response.status_code == 400
    assert "SQL" not in response.text and "psycopg" not in response.text


def test_rate_limiter_keys_on_the_cloudflare_visitor_ip():
    """SCENARIO: Two visitors behind the same Cloudflare edge address.
    INPUT: limiter_key() with and without CF-Connecting-IP
    EXPECTED: the header value is the bucket key; without it the socket
              address is used (one visitor cannot exhaust the other's quota).
    """
    from starlette.requests import Request

    from dependency import limiter_key

    def request_with(headers: dict) -> Request:
        raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
        return Request({"type": "http", "headers": raw, "client": ("10.0.0.9", 1234)})

    assert limiter_key(request_with({"CF-Connecting-IP": "203.0.113.7"})) == "203.0.113.7"
    assert limiter_key(request_with({})) == "10.0.0.9"
