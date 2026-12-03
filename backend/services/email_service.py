import logging
import smtplib
from email.message import EmailMessage

from config import settings

logger = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
# A background task that hangs on a dead mail server would otherwise pin a
# worker thread indefinitely; the send is best-effort either way.
SMTP_TIMEOUT_SECONDS = 15

RESET_CODE_TTL_MINUTES = 3


def send_email(target_email: str, subject: str, body: str) -> bool:
    """Best-effort plain-text send. True only when SMTP accepted the message.

    Callers run inside FastAPI BackgroundTasks and must not depend on the
    return value for correctness — a mail outage cannot roll back the user row
    it belongs to. Failures are logged (never the body: it carries the
    verification code) so an SMTP problem shows up in server logs instead of
    dying in a print().
    """
    msg = EmailMessage()
    msg.set_content(body)
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_EMAIL
    msg["To"] = target_email

    try:
        with smtplib.SMTP_SSL(
            SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS
        ) as server:
            server.login(settings.SMTP_EMAIL, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception:
        logger.exception("Failed to send '%s' email", subject)
        return False


def send_reset_email(target_email: str, code: str) -> bool:
    # The copy used to promise 10 minutes while create_password_reset_code
    # expires the row after 3 — the email now states the real lifetime.
    return send_email(
        target_email,
        "TrashVision Password Reset",
        f"""
    Hello,

    You requested a password reset for your TrashVision account.
    Your 6-digit verification code is: {code}

    This code will expire in {RESET_CODE_TTL_MINUTES} minutes. If you did not request this, please ignore this email.

    Best regards,
    TrashVision Team
    """,
    )


def send_verification_email(target_email: str, code: str, ttl_minutes: int) -> bool:
    return send_email(
        target_email,
        "Verify your TrashVision email",
        f"""
    Hello,

    Thanks for signing up for TrashVision.
    Your 6-digit verification code is: {code}

    This code will expire in {ttl_minutes} minutes. Enter it in the app under
    "Verify email" to confirm this address.

    If you did not create a TrashVision account, you can ignore this email.

    Best regards,
    TrashVision Team
    """,
    )
