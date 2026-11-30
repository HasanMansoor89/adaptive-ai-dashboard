import logging
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_email_provider, get_storage
from app.core.config import Settings, get_settings
from app.infra.db import get_db
from app.infra.email import EmailProviderAdapter
from app.infra.storage import StorageAdapter
from app.models.entities import User
from app.schemas.email import (
    EmailDeliveryOut,
    EmailDraftRequest,
    EmailReconcileRequest,
    EmailSendConfirmRequest,
    GmailConnectUrlOut,
    GmailIntegrationStatusOut,
)
from app.services.email import (
    build_gmail_connect_url,
    complete_gmail_oauth_callback,
    confirm_and_send_email,
    create_email_draft,
    disconnect_gmail,
    get_gmail_status,
    list_project_emails,
    reconcile_unknown_email,
)

router = APIRouter(tags=["email"])
logger = logging.getLogger("aad.email")


def _gmail_callback_redirect(
    frontend_url: str, *, error_code: str | None = None
) -> RedirectResponse:
    params = {"gmail_error": error_code} if error_code else {"gmail_connected": "1"}
    return RedirectResponse(
        url=f"{frontend_url}/?{urlencode(params)}",
        status_code=status.HTTP_302_FOUND,
    )


@router.get("/integrations/gmail/status", response_model=GmailIntegrationStatusOut)
def gmail_status_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GmailIntegrationStatusOut:
    return get_gmail_status(db, user_id=current_user.id, settings=settings)


@router.get("/integrations/gmail/connect", response_model=GmailConnectUrlOut)
def gmail_connect_endpoint(
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: EmailProviderAdapter = Depends(get_email_provider),
) -> GmailConnectUrlOut:
    url = build_gmail_connect_url(user_id=current_user.id, settings=settings, provider=provider)
    return GmailConnectUrlOut(authorize_url=url)


@router.get("/integrations/gmail/callback")
def gmail_callback_endpoint(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: EmailProviderAdapter = Depends(get_email_provider),
) -> RedirectResponse:
    base_redirect = settings.frontend_url.rstrip("/")
    if error:
        error_code = (
            "access_denied"
            if error == "access_denied"
            else "provider_unavailable"
            if error in {"server_error", "temporarily_unavailable"}
            else "authorization_failed"
        )
        return _gmail_callback_redirect(base_redirect, error_code=error_code)
    if not code or not state:
        return _gmail_callback_redirect(base_redirect, error_code="missing_parameters")

    try:
        complete_gmail_oauth_callback(
            db, code=code, state=state, settings=settings, provider=provider
        )
    except HTTPException as exc:
        db.rollback()
        if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            error_code = "oauth_not_configured"
        elif exc.status_code == status.HTTP_400_BAD_REQUEST:
            error_code = "invalid_state"
        else:
            error_code = "authorization_failed"
        logger.warning("Gmail OAuth callback rejected (%s).", error_code)
        return _gmail_callback_redirect(base_redirect, error_code=error_code)
    except httpx.HTTPStatusError as exc:
        db.rollback()
        error_code = (
            "authorization_failed"
            if 400 <= exc.response.status_code < 500
            else "provider_unavailable"
        )
        logger.warning(
            "Gmail OAuth provider returned HTTP %d during callback.",
            exc.response.status_code,
        )
        return _gmail_callback_redirect(base_redirect, error_code=error_code)
    except httpx.HTTPError as exc:
        db.rollback()
        logger.warning("Gmail OAuth callback transport failure (%s).", type(exc).__name__)
        return _gmail_callback_redirect(base_redirect, error_code="provider_unavailable")
    except Exception as exc:
        db.rollback()
        logger.error("Gmail OAuth callback failed (%s).", type(exc).__name__)
        return _gmail_callback_redirect(base_redirect, error_code="callback_failed")

    return _gmail_callback_redirect(base_redirect)


@router.delete("/integrations/gmail", status_code=status.HTTP_204_NO_CONTENT)
def gmail_disconnect_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: EmailProviderAdapter = Depends(get_email_provider),
) -> None:
    disconnect_gmail(db, user_id=current_user.id, settings=settings, provider=provider)


@router.post(
    "/projects/{project_id}/emails/draft",
    response_model=EmailDeliveryOut,
    status_code=status.HTTP_201_CREATED,
)
def create_email_draft_endpoint(
    project_id: str,
    body: EmailDraftRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> EmailDeliveryOut:
    return create_email_draft(
        db,
        project_id=project_id,
        user_id=current_user.id,
        req=body,
        storage=storage,
        settings=settings,
    )


@router.get("/projects/{project_id}/emails", response_model=list[EmailDeliveryOut])
def list_project_emails_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EmailDeliveryOut]:
    return list_project_emails(db, project_id=project_id, user_id=current_user.id)


@router.post("/emails/{delivery_id}/send", response_model=EmailDeliveryOut)
def confirm_and_send_email_endpoint(
    delivery_id: str,
    body: EmailSendConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    provider: EmailProviderAdapter = Depends(get_email_provider),
) -> EmailDeliveryOut:
    return confirm_and_send_email(
        db,
        delivery_id=delivery_id,
        user_id=current_user.id,
        req=body,
        storage=storage,
        settings=settings,
        provider=provider,
    )


@router.post("/emails/{delivery_id}/reconcile", response_model=EmailDeliveryOut)
def reconcile_email_endpoint(
    delivery_id: str,
    body: EmailReconcileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmailDeliveryOut:
    return reconcile_unknown_email(db, delivery_id=delivery_id, user_id=current_user.id, req=body)
