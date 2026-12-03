from sqlalchemy import Column, String, Integer, DateTime, Boolean
from database import Base


class EmailVerification(Base):
    """One issued sign-up verification code.

    Mirrors PasswordReset deliberately: only the argon2 hash of the 6-digit
    code is stored, so a database leak cannot be replayed against the API.
    A new code marks every earlier unused code for the same address used, and
    the code expires after EMAIL_VERIFICATION_TTL_MINUTES.
    """

    __tablename__ = "email_verifications"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, index=True)
    code = Column(String)
    expires_at = Column(DateTime(timezone=True))
    used = Column(Boolean, default=False)
