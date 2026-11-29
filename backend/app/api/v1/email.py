from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, status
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
    if error or not code or not state:
        qs = urlencode({"gmail_error": error or "missing_code_or_state"})
        return RedirectResponse(url=f"{base_redirect}/?{qs}", status_code=status.HTTP_302_FOUND)

    complete_gmail_oauth_callback(db, code=code, state=state, settings=settings, provider=provider)
    return RedirectResponse(
        url=f"{base_redirect}/?gmail_connected=1", status_code=status.HTTP_302_FOUND
    )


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
