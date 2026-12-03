import secrets
import uuid
from uuid import UUID
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from models.user import User
from models.password_reset import PasswordReset
from models.email_verification import EmailVerification
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta, timezone
from config import settings
from fastapi import HTTPException, status

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

# Sign-up policy, shared by the request schema (first line of defence) and the
# service functions (so a direct service call cannot skip it). The maximum
# exists because argon2 over a multi-megabyte string is a cheap way to burn
# CPU on every register/reset attempt.
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 128
NAME_MAX_LENGTH = 80
EMAIL_MAX_LENGTH = 254

# Verification codes follow the reset-code pattern: short-lived, hashed at
# rest, and rate-limited at the route. 10 minutes at 5 attempts/minute caps a
# brute force at ~50 guesses out of 900k codes.
EMAIL_VERIFICATION_TTL_MINUTES = 10


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def validate_password(password: str) -> None:
    """Length policy for any password we are about to store.

    Deliberately does NOT strip whitespace: a passphrase may legitimately
    begin or end with a space, and silently trimming it would store a
    different credential than the user typed (and one they could not
    reproduce from another client).
    """
    if not isinstance(password, str) or len(password) < PASSWORD_MIN_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must be at least {PASSWORD_MIN_LENGTH} characters.",
        )
    if len(password) > PASSWORD_MAX_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must be at most {PASSWORD_MAX_LENGTH} characters.",
        )


def create_token(user_id: uuid.UUID, role: str, name: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "role": role,
        "name": name,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access"
    }

    return jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM
    )


def user_payload(user: User) -> dict:
    """The `user` object both /auth/login and /auth/register return.

    `email` is included because clients had to remember the address they
    typed instead (the mobile app fell back to it for the profile screen).
    `is_verified` lets the app prompt for verification without a second call.
    """
    return {
        "user_id": str(user.user_id),
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_verified": bool(user.is_verified),
    }


def create_session_payload(user: User) -> dict:
    return {
        "access_token": create_token(
            user_id=user.user_id, role=user.role, name=user.name
        ),
        "token_type": "bearer",
        "user": user_payload(user),
    }


# Create User
def register_user(
    db: Session,
    name: str,
    email: str,
    password: str,
    accepted_terms_version: str,
    role: str = "community",
):
    clean_name = name.strip()
    clean_email = email.strip().lower()
    terms_version = (accepted_terms_version or "").strip()

    if not clean_name or not clean_email or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fields cannot be empty or contain only whitespace."
        )

    if len(clean_name) > NAME_MAX_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Name must be at most {NAME_MAX_LENGTH} characters."
        )

    if len(clean_email) > EMAIL_MAX_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email format."
        )

    if "@" not in clean_email or "." not in clean_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Invalid email format."
        )

    # Consent is part of the account record, not just a UI checkbox: the app
    # sends the legal document version it displayed, and no version means no
    # account (a direct POST cannot skip the checkbox any more).
    if not terms_version:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must accept the Terms of Service and Privacy Policy."
        )

    validate_password(password)

    existing = db.query(User).filter(User.email == clean_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )

    try:
        user = User(
            name=clean_name,
            email=clean_email,
            password_hash=hash_password(password),
            role=role,
            accepted_terms_at=datetime.now(timezone.utc),
            accepted_terms_version=terms_version[:16],
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        # Registration signs the user in: returning the same session shape as
        # /auth/login removes the old "register, then type it all again" step.
        return create_session_payload(user)
    except IntegrityError:
        # The check above is racy: two concurrent sign-ups for the same
        # address can both pass it and one hits the unique index. That used to
        # surface as a 500 "Internal server error during registration"; it is
        # the same conflict the pre-check reports.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error during registration."
        )


def login_user(db: Session, email: str, password: str):
    clean_email = email.strip().lower()
    
    user = db.query(User).filter(User.email == clean_email).first()
    error_msg = "Invalid email or password"
    
    if not user:
        raise HTTPException(status_code=401, detail=error_msg)
    
    if not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail=error_msg)
    
    user.last_login = datetime.now(timezone.utc)
    db.commit()
    
    return create_session_payload(user)


# Email verification
def create_email_verification_code(db: Session, email: str):
    """Issue a fresh 6-digit code for an unverified account.

    Returns the raw code (for the caller to email) or None when the address
    has no account or is already verified. None is also what an unknown
    address returns, so the resend endpoint cannot be used to test whether an
    address is registered.
    """
    email = email.lower().strip()
    user = db.query(User).filter(User.email == email).first()

    if not user or user.is_verified:
        return None

    # Only the newest code may be used.
    db.query(EmailVerification).filter(
        EmailVerification.email == email,
        EmailVerification.used == False
    ).update({"used": True})

    raw_code = f"{secrets.randbelow(900000) + 100000}"
    entry = EmailVerification(
        email=email,
        code=pwd_context.hash(raw_code),
        expires_at=datetime.now(timezone.utc)
        + timedelta(minutes=EMAIL_VERIFICATION_TTL_MINUTES),
    )

    db.add(entry)
    db.commit()

    return raw_code


def verify_email_code(db: Session, email: str, code: str) -> bool:
    email = email.lower().strip()

    record = db.query(EmailVerification).filter(
        EmailVerification.email == email,
        EmailVerification.used == False,
        EmailVerification.expires_at > datetime.now(timezone.utc)
    ).order_by(EmailVerification.id.desc()).first()

    if not record or not pwd_context.verify(code, record.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code"
        )

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    user.is_verified = True
    record.used = True
    db.commit()
    return True


# Reset Password
def create_password_reset_code(db: Session, email: str):
    email = email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    
    if not user:
        return None
    db.query(PasswordReset).filter(
        PasswordReset.email == email, 
        PasswordReset.used == False
    ).update({"used": True})
    
    raw_code = f"{secrets.randbelow(900000)+100000}"
    hashed_code = pwd_context.hash(raw_code)
    expires = datetime.now(timezone.utc) + timedelta(minutes=3)
    
    reset_entry = PasswordReset(
        email=email, 
        code=hashed_code, 
        expires_at=expires
    )

    db.add(reset_entry)
    db.commit()
    
    return raw_code
    
def verify_and_update_password(db: Session, email: str, code: str, new_password: str):
    email = email.lower().strip()

    reset_request = db.query(PasswordReset).filter(
        PasswordReset.email == email,
        PasswordReset.used == False,
        PasswordReset.expires_at > datetime.now(timezone.utc)
    ).order_by(PasswordReset.id.desc()).first()

    if not reset_request or not pwd_context.verify(code, reset_request.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code"
        )

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    # Same length policy as registration — a reset must not be able to set a
    # password that registration would have rejected.
    validate_password(new_password)
    new_hashed = pwd_context.hash(new_password)
    user.password_hash = new_hashed
    # Pre-Deployment Checklist (security/sessions): birth-marks the password
    # change so every token issued BEFORE this instant is rejected by
    # get_current_user — a reset kills all old 30-day sessions, not just the
    # client's active one. dependency.py applies a small leeway so a token
    # minted in the same wall-clock second as the write (login racing a
    # concurrent reset) is not spuriously rejected.
    user.password_changed_at = datetime.now(timezone.utc)
    reset_request.used = True
    db.commit()
    return True



# CRUD
def remove_user(db: Session, target_user_id: UUID, current_admin_id: UUID):
    user = db.query(User).filter(User.user_id == target_user_id).first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="User not found"
        )
        
    if target_user_id == current_admin_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="You cannot delete your own admin account."
        )

    try:
        db.delete(user)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error during deletion."
        )
        
    return True
