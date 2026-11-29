from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    create_signed_token,
    hash_password,
    verify_password,
    verify_signed_token,
)
from app.models.entities import User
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
