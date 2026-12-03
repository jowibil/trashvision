import logging
from uuid import UUID
from fastapi import APIRouter, Depends, Request, BackgroundTasks, status
from sqlalchemy.orm import Session
from services.email_service import send_reset_email, send_verification_email
from services import auth_service
from database import get_db
from services.auth_service import (
    register_user,
    login_user,
    EMAIL_VERIFICATION_TTL_MINUTES,
)
from dependency import require_role, limiter, get_current_active_admin
from models import User
from routes.helper.utils import (
    RegisterRequest,
    LoginRequest,
    ResetPasswordRequest,
    ForgotPasswordRequest,
    VerifyEmailRequest,
    LoginResponse,
)


logger = logging.getLogger(__name__)

router = APIRouter()


def _queue_verification_code(
    db: Session, email: str, background_tasks: BackgroundTasks
) -> None:
    """Issue + queue a verification code without failing the caller.

    Creating the code commits on the same session the user row came from. A
    failure here used to bubble up as a 500 for a sign-up that had in fact
    succeeded, leaving the client reporting an error for an account that
    exists. Issuance and mail are best-effort by design.
    """
    try:
        raw_code = auth_service.create_email_verification_code(db, email)
    except Exception:
        db.rollback()
        logger.exception("Could not issue an email verification code")
        return

    if raw_code:
        background_tasks.add_task(
            send_verification_email,
            email,
            raw_code,
            EMAIL_VERIFICATION_TTL_MINUTES,
        )



@router.post("/register", response_model=LoginResponse)
# SECURITY (audit 2026-10-28): unrate-limited registration allowed mass fake
# account creation; 3/minute per IP is plenty for real sign-ups.
@limiter.limit("3/minute")
def register(
    request: Request,
    data: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Create an account and sign it in.

    Returns the same payload as /auth/login so the app does not throw the user
    back to a blank login form (it used to). The verification email is queued
    AFTER the response: a mail outage must not fail the sign-up or roll back
    the user row.
    """
    session = register_user(
        db,
        data.name,
        data.email,
        data.password,
        accepted_terms_version=data.accepted_terms_version,
        role="community",
    )

    _queue_verification_code(db, data.email, background_tasks)

    return session

@router.post("/login", response_model=LoginResponse)
@limiter.limit("5/minute")
async def login( request: Request, data: LoginRequest, db: Session = Depends(get_db)):
    return auth_service.login_user(db, data.email, data.password) 


@router.post("/verify-email")
# 6-digit codes over a 10-minute life: 5/minute caps an attacker at ~50
# guesses per code (1-in-18,000), the same trade-off as /reset-password.
@limiter.limit("5/minute")
def verify_email(
    request: Request,
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
):
    auth_service.verify_email_code(db, payload.email, payload.code)
    return {"message": "Email verified"}


@router.post("/verify-email/resend")
@limiter.limit("3/minute")
def resend_verification_email(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("community")),
):
    """Send a fresh code to the signed-in account's address.

    The response is identical for "already verified", "just sent" and "no
    account", so the endpoint cannot be used to probe which addresses exist.
    """
    if not current_user.is_verified:
        _queue_verification_code(db, current_user.email, background_tasks)

    return {"message": "If this address still needs verification, a code has been sent."}

@router.get("/users")
def get_all_users(db: Session = Depends(get_db), admin = Depends(require_role("admin"))):
    return db.query(User).all()

@router.post("/forgot-password")
# SECURITY (audit 2026-10-28): this endpoint triggers a real SMTP send per
# call, so an unlimited loop is an email-bombing channel against any address
# (not just TrashVision accounts). 3/minute per IP.
@limiter.limit("3/minute")
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest, 
    background_tasks: BackgroundTasks, 
    db: Session = Depends(get_db)):
    raw_code = auth_service.create_password_reset_code(db, payload.email)
    if raw_code:
        background_tasks.add_task(send_reset_email, payload.email, raw_code)
    return {"message": "If this email is registered, a code has been sent."}

@router.post("/reset-password")
# SECURITY (audit 2026-10-28): the 6-digit reset code has no attempt counter
# (schema change would be needed), so per-IP throttling is the anti-brute-
# force control: 5/minute means ~15 guesses inside the 3-minute code lifetime
# — a ~1-in-60,000 chance per window instead of a spray over all 900k codes.
@limiter.limit("5/minute")
async def reset_password(
    request: Request,
    payload: ResetPasswordRequest, 
    db: Session = Depends(get_db)):
    auth_service.verify_and_update_password(db, payload.email, payload.code, payload.new_password)
    return {"message": "Password updated successfully"}

@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_route(
    user_id: UUID, 
    db: Session = Depends(get_db),
    current_admin = Depends(get_current_active_admin)):
    auth_service.remove_user(
        db=db, 
        target_user_id=user_id, 
        current_admin_id=current_admin.user_id
    )
    
    return None
