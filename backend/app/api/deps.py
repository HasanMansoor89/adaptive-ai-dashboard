from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.infra.db import get_db
from app.infra.email import EmailProviderAdapter, GmailEmailProvider
from app.infra.mailer import PasswordResetMailer, SmtpPasswordResetMailer
from app.infra.queue import JobQueue, LocalJobQueueAdapter, RedisJobQueueAdapter
from app.infra.storage import LocalPrivateStorageAdapter, StorageAdapter
from app.models.entities import User
from app.services.auth import resolve_user_from_token

_bearer_scheme = HTTPBearer(auto_error=False)


def get_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    return LocalPrivateStorageAdapter(settings.resolved_storage_dir)


def get_job_queue(settings: Settings = Depends(get_settings)) -> JobQueue:
    if settings.job_queue_backend == "redis":
        return RedisJobQueueAdapter(
            redis_url=settings.redis_url,
            queue_key=settings.redis_queue_key,
        )
    return LocalJobQueueAdapter()


def get_email_provider(settings: Settings = Depends(get_settings)) -> EmailProviderAdapter:
    return GmailEmailProvider(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        redirect_uri=settings.google_redirect_uri,
    )


def get_password_reset_mailer(
    settings: Settings = Depends(get_settings),
) -> PasswordResetMailer | None:
    if not settings.smtp_configured:
        return None
    return SmtpPasswordResetMailer(
        host=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_user,
        password=settings.smtp_password,
        from_email=settings.smtp_from_email,
        use_tls=settings.smtp_use_tls,
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    token: str | None = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        token = credentials.credentials
    if token is None:
        token = request.cookies.get(settings.cookie_name)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    user = resolve_user_from_token(db, token, settings)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )
    return user
