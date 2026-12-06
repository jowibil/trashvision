"""IT411 module: Email Service (SMTP delivery, verification and reset mail)."""

import pytest

from services import email_service

pytestmark = pytest.mark.it411(module="Email Service", type="Unit")


class FakeSMTP:
    """Stand-in for smtplib.SMTP_SSL that records what was sent."""

    instances = []
    messages = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.logged_in = None
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def login(self, user, password):
        self.logged_in = (user, password)

    def send_message(self, msg):
        FakeSMTP.messages.append(msg)

    @classmethod
    def reset(cls):
        cls.instances = []
        cls.messages = []


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.reset()
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def test_send_email_delivers_over_smtp_ssl(smtp):
    """SCENARIO: The mail helper sends a plain-text message to Gmail SMTP.
    INPUT: send_email("juan@example.com", "Subject", "Body")
    EXPECTED: True, one SMTP_SSL connection on port 465 that logged in and
              accepted exactly one message.
    """
    assert email_service.send_email("juan@example.com", "Subject", "Body") is True
    assert len(smtp.instances) == 1
    assert smtp.instances[0].port == 465
    assert smtp.instances[0].logged_in is not None
    assert len(smtp.messages) == 1


def test_send_email_sets_recipient_and_subject_headers(smtp):
    """SCENARIO: The envelope headers must address the right citizen.
    INPUT: send_email to juan@example.com with subject "Subject"
    EXPECTED: the message To header is the citizen address and Subject matches.
    """
    email_service.send_email("juan@example.com", "Subject", "Body")
    message = smtp.messages[0]
    assert message["To"] == "juan@example.com"
    assert message["Subject"] == "Subject"
    assert message.get_content().strip() == "Body"


def test_send_email_returns_false_when_smtp_is_unreachable(monkeypatch):
    """SCENARIO: SMTP is down while a background task tries to send.
    INPUT: SMTP_SSL raises OSError("smtp unreachable")
    EXPECTED: False is returned and the exception is logged, never raised.
    """

    def boom(*args, **kwargs):
        raise OSError("smtp unreachable")

    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", boom)
    assert email_service.send_email("juan@example.com", "Subject", "Body") is False


def test_send_email_returns_false_when_login_fails(monkeypatch):
    """SCENARIO: The SMTP account is rejected while connecting.
    INPUT: login() raises smtplib.SMTPAuthenticationError
    EXPECTED: False is returned; the sign-up flow is not failed by mail.
    """
    import smtplib

    class RejectingSMTP(FakeSMTP):
        def login(self, user, password):
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", RejectingSMTP)
    assert email_service.send_email("juan@example.com", "Subject", "Body") is False


def test_verification_email_carries_code_and_ttl(smtp):
    """SCENARIO: A new account is issued an email verification code.
    INPUT: send_verification_email("juan@example.com", "123456", 10)
    EXPECTED: the body contains the code and the 10-minute lifetime.
    """
    assert email_service.send_verification_email("juan@example.com", "123456", 10)
    body = smtp.messages[0].get_content()
    assert "123456" in body
    assert "10 minutes" in body
    assert "Verify" in smtp.messages[0]["Subject"]


def test_reset_email_states_the_real_three_minute_lifetime(smtp):
    """SCENARIO: A citizen requests a password reset code.
    INPUT: send_reset_email("juan@example.com", "654321")
    EXPECTED: the body carries the code and the real 3-minute expiry.
    """
    assert email_service.send_reset_email("juan@example.com", "654321")
    body = smtp.messages[0].get_content()
    assert "654321" in body
    assert f"{email_service.RESET_CODE_TTL_MINUTES} minutes" in body
    assert email_service.RESET_CODE_TTL_MINUTES == 3


def test_smtp_timeout_is_bounded():
    """SCENARIO: A dead mail server must not pin a worker thread.
    INPUT: inspect SMTP_TIMEOUT_SECONDS
    EXPECTED: the timeout is set and at most 30 seconds.
    """
    assert 0 < email_service.SMTP_TIMEOUT_SECONDS <= 30


def test_expired_verification_code_is_refused():
    """SCENARIO: A citizen enters an old verification code after the 10 minutes.
    INPUT: verify_email_code() where the expiry-filtered lookup finds no row
    EXPECTED: HTTP 400 "Invalid or expired verification code"; nothing is
              marked verified.
    """
    from unittest.mock import MagicMock

    from fastapi import HTTPException

    from services import auth_service

    empty_query = MagicMock()
    empty_query.filter.return_value.order_by.return_value.first.return_value = None
    db = MagicMock()
    db.query.return_value = empty_query

    with pytest.raises(HTTPException) as expired:
        auth_service.verify_email_code(db, "juan@example.com", "123456")
    assert expired.value.status_code == 400
    assert "expired" in expired.value.detail
    db.commit.assert_not_called()


def test_verification_codes_live_for_ten_minutes():
    """SCENARIO: The copy in the verification mail must match the real expiry.
    INPUT: auth_service.EMAIL_VERIFICATION_TTL_MINUTES
    EXPECTED: exactly 10 minutes.
    """
    from services import auth_service

    assert auth_service.EMAIL_VERIFICATION_TTL_MINUTES == 10
