import hashlib
import secrets
from datetime import UTC, timedelta
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    create_signed_token,
    hash_password,
    utc_now,
    verify_password,
    verify_signed_token,
)
from app.infra.mailer import PasswordResetMailer
from app.models.entities import PasswordResetToken, User
from app.schemas.auth import ForgotPasswordResponse
from app.services.audit import record_audit_event


def normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized or "." not in normalized.split("@", 1)[-1]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Please enter a valid email address.",
        )
    return normalized


def register_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    settings: Settings,
) -> tuple[User, str]:
    normalized_email = normalize_email(email)
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        id=str(uuid4()),
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.register",
        object_type="user",
        object_id=user.id,
    )
    db.commit()
    db.refresh(user)

    token = create_session_token(user.id, settings)
    return user, token


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    settings: Settings,
) -> tuple[User, str]:
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.login",
        object_type="user",
        object_id=user.id,
    )
    db.commit()
    return user, create_session_token(user.id, settings)


def create_session_token(user_id: str, settings: Settings) -> str:
    return create_signed_token(
        {"purpose": "session", "sub": user_id},
        secret_key=settings.secret_key,
        ttl_seconds=settings.session_ttl_seconds,
    )


def resolve_user_from_token(db: Session, token: str, settings: Settings) -> User | None:
    payload = verify_signed_token(token, secret_key=settings.secret_key, expected_purpose="session")
    if payload is None:
        return None
    user_id = payload.get("sub")
    if not isinstance(user_id, str):
        return None
    return db.get(User, user_id)


def request_password_reset(
    db: Session,
    *,
    email: str,
    settings: Settings,
    mailer: PasswordResetMailer | None = None,
) -> ForgotPasswordResponse:
    """Issue a single-use password-reset token without leaking account existence."""
    normalized = normalize_email(email)
    generic_msg = (
        "If an account with that email exists, password reset instructions have been issued."
    )

    if (
        mailer is None
        and not settings.smtp_configured
        and settings.app_env not in {"development", "test"}
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset email delivery is not configured.",
        )

    user = db.scalar(select(User).where(User.email == normalized))
    if user is None:
        return ForgotPasswordResponse(
            message=generic_msg,
            delivery_mode="smtp"
            if (mailer is not None or settings.smtp_configured)
            else "dev_preview",
            dev_reset_url=None,
        )

    now = utc_now()
    open_tokens = db.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
    ).all()
    for prev in open_tokens:
        prev.used_at = now

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    reset_row = PasswordResetToken(
        id=str(uuid4()),
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now + timedelta(seconds=settings.password_reset_ttl_seconds),
    )
    db.add(reset_row)
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.password_reset_requested",
        object_type="user",
        object_id=user.id,
    )
    db.commit()

    reset_url = f"{settings.frontend_url.rstrip('/')}/reset-password?token={raw_token}"
    ttl_minutes = max(1, settings.password_reset_ttl_seconds // 60)

    if mailer is not None:
        mailer.send_password_reset(
            to_email=user.email, reset_url=reset_url, ttl_minutes=ttl_minutes
        )
        return ForgotPasswordResponse(
            message=generic_msg,
            delivery_mode="smtp",
            dev_reset_url=None,
        )

    return ForgotPasswordResponse(
        message=(
            "SMTP is not configured in local dev. Use the single-use verification link below "
            "to reset your password."
        ),
        delivery_mode="dev_preview",
        dev_reset_url=reset_url,
    )


def confirm_password_reset(db: Session, *, token: str, new_password: str) -> None:
    """Verify a single-use reset token and update the user's password."""
    token_hash = hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
    token_row = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    if token_row is None or token_row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset link is invalid or has already been used.",
        )

    exp = (
        token_row.expires_at.replace(tzinfo=UTC)
        if token_row.expires_at.tzinfo is None
        else token_row.expires_at
    )
    if exp <= utc_now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset link has expired. Request a new one.",
        )

    user = db.get(User, token_row.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account not found for reset token.",
        )

    user.password_hash = hash_password(new_password)
    token_row.used_at = utc_now()
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.password_reset_completed",
        object_type="user",
        object_id=user.id,
    )
    db.commit()
