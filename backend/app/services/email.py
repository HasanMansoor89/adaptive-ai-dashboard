import re
from datetime import UTC
from uuid import uuid4

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    create_signed_token,
    decrypt_secret,
    encrypt_secret,
    utc_now,
    verify_signed_token,
)
from app.infra.email import (
    GMAIL_SCOPES,
    EmailAttachment,
    EmailProviderAdapter,
    EmailProviderUnavailable,
    EmailReauthorizationRequired,
)
from app.infra.storage import StorageAdapter
from app.models.entities import EmailDelivery, ExportRecord, OAuthConnection
from app.schemas.email import (
    EmailDeliveryOut,
    EmailDraftRequest,
    EmailReconcileRequest,
    EmailSendConfirmRequest,
    GmailIntegrationStatusOut,
)
from app.services.audit import record_audit_event
from app.services.projects import get_owned_project_or_404

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _encryption_secret(settings: Settings) -> str:
    return settings.token_encryption_key.strip() or settings.secret_key


def _validate_recipients(raw_recipients: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in raw_recipients:
        addr = item.strip()
        if not addr or not _EMAIL_RE.match(addr):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid recipient email address: '{item}'.",
            )
        if addr.lower() not in {c.lower() for c in cleaned}:
            cleaned.append(addr)
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="At least one valid recipient is required.",
        )
    return cleaned


def _to_delivery_out(row: EmailDelivery) -> EmailDeliveryOut:
    return EmailDeliveryOut(
        id=row.id,
        project_id=row.project_id,
        provider=row.provider,
        connected_email=row.connected_email,
        recipients=row.recipients_json,
        subject=row.subject,
        body=row.body,
        attachment_ids=row.attachment_ids_json,
        status=row.status,
        provider_message_id=row.provider_message_id,
        error_message=row.error_message,
        confirmed_at=row.confirmed_at,
        sent_at=row.sent_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def get_gmail_status(db: Session, *, user_id: str, settings: Settings) -> GmailIntegrationStatusOut:
    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    return GmailIntegrationStatusOut(
        configured=settings.gmail_oauth_configured,
        connected=conn is not None,
        connected_email=conn.connected_email if conn else None,
        scopes=conn.scopes_json if conn else list(GMAIL_SCOPES),
        redirect_uri=settings.google_redirect_uri,
    )


def build_gmail_connect_url(
    *, user_id: str, settings: Settings, provider: EmailProviderAdapter
) -> str:
    if not settings.gmail_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google Cloud OAuth is not configured. Set GOOGLE_CLIENT_ID and "
                "GOOGLE_CLIENT_SECRET in backend/.env."
            ),
        )
    state = create_signed_token(
        {"purpose": "gmail_oauth_state", "sub": user_id},
        secret_key=settings.secret_key,
        ttl_seconds=600,
    )
    return provider.build_authorize_url(state=state)


def complete_gmail_oauth_callback(
    db: Session,
    *,
    code: str,
    state: str,
    settings: Settings,
    provider: EmailProviderAdapter,
) -> OAuthConnection:
    if not settings.gmail_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Cloud OAuth is not configured.",
        )

    payload = verify_signed_token(
        state, secret_key=settings.secret_key, expected_purpose="gmail_oauth_state"
    )
    if payload is None or not isinstance(payload.get("sub"), str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state parameter.",
        )
    user_id = str(payload["sub"])

    token_res = provider.exchange_code(code=code)
    enc_secret = _encryption_secret(settings)
    enc_access = encrypt_secret(token_res.access_token, enc_secret)
    enc_refresh = (
        encrypt_secret(token_res.refresh_token, enc_secret) if token_res.refresh_token else None
    )

    existing = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    if existing is None:
        conn = OAuthConnection(
            id=str(uuid4()),
            user_id=user_id,
            provider="gmail",
            connected_email=token_res.connected_email,
            access_token_encrypted=enc_access,
            refresh_token_encrypted=enc_refresh,
            scopes_json=token_res.scopes,
            expires_at=token_res.expires_at,
        )
        db.add(conn)
    else:
        conn = existing
        conn.connected_email = token_res.connected_email
        conn.access_token_encrypted = enc_access
        if enc_refresh is not None:
            conn.refresh_token_encrypted = enc_refresh
        conn.scopes_json = token_res.scopes
        conn.expires_at = token_res.expires_at
        conn.updated_at = utc_now()

    db.flush()
    record_audit_event(
        db,
        actor_user_id=user_id,
        action="integration.gmail_connected",
        object_type="oauth_connection",
        object_id=conn.id,
        metadata={"connected_email": conn.connected_email, "scopes": conn.scopes_json},
    )
    db.commit()
    db.refresh(conn)
    return conn


def disconnect_gmail(
    db: Session,
    *,
    user_id: str,
    settings: Settings,
    provider: EmailProviderAdapter,
) -> None:
    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    if conn is None:
        return

    enc_secret = _encryption_secret(settings)
    raw_token = decrypt_secret(conn.access_token_encrypted, enc_secret)
    if raw_token:
        try:
            provider.revoke_token(token=raw_token)
        except Exception:
            pass  # Best-effort upstream revoke; local disconnect always succeeds

    conn_id = conn.id
    db.delete(conn)
    record_audit_event(
        db,
        actor_user_id=user_id,
        action="integration.gmail_disconnected",
        object_type="oauth_connection",
        object_id=conn_id,
    )
    db.commit()


def _load_attachments(
    db: Session,
    *,
    project_id: str,
    attachment_ids: list[str],
    storage: StorageAdapter,
    settings: Settings,
) -> list[EmailAttachment]:
    attachments: list[EmailAttachment] = []
    total_bytes = 0
    for exp_id in attachment_ids:
        rec = db.get(ExportRecord, exp_id)
        if rec is None or rec.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Attachment '{exp_id}' not found in project.",
            )
        raw = storage.get_bytes(rec.storage_key)
        total_bytes += len(raw)
        if total_bytes > settings.max_email_attachment_bytes:
            limit_mb = settings.max_email_attachment_bytes // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Total attachment size exceeds {limit_mb} MB limit.",
            )
        mime = (
            "application/pdf"
            if rec.output_type == "pdf"
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        attachments.append(EmailAttachment(filename=rec.filename, mime_type=mime, content=raw))
    return attachments


def create_email_draft(
    db: Session,
    *,
    project_id: str,
    user_id: str,
    req: EmailDraftRequest,
    storage: StorageAdapter,
    settings: Settings,
) -> EmailDeliveryOut:
    """Create a reviewable email draft without sending anything."""
    get_owned_project_or_404(db, project_id=project_id, owner_id=user_id)
    recipients = _validate_recipients(req.recipients)
    _load_attachments(
        db,
        project_id=project_id,
        attachment_ids=req.attachment_ids,
        storage=storage,
        settings=settings,
    )

    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    connected_email = conn.connected_email if conn else "not-connected"

    delivery = EmailDelivery(
        id=str(uuid4()),
        project_id=project_id,
        user_id=user_id,
        provider="gmail",
        connected_email=connected_email,
        recipients_json=recipients,
        subject=req.subject.strip(),
        body=req.body.strip(),
        attachment_ids_json=req.attachment_ids,
        status="draft",
        idempotency_key=f"email:{uuid4().hex}",
    )
    db.add(delivery)
    record_audit_event(
        db,
        actor_user_id=user_id,
        action="email.draft_created",
        object_type="email_delivery",
        object_id=delivery.id,
        metadata={"project_id": project_id, "recipient_count": len(recipients)},
    )
    db.commit()
    db.refresh(delivery)
    return _to_delivery_out(delivery)


def list_project_emails(db: Session, *, project_id: str, user_id: str) -> list[EmailDeliveryOut]:
    get_owned_project_or_404(db, project_id=project_id, owner_id=user_id)
    rows = db.scalars(
        select(EmailDelivery)
        .where(EmailDelivery.project_id == project_id)
        .order_by(EmailDelivery.created_at.desc())
    ).all()
    return [_to_delivery_out(r) for r in rows]


def _get_owned_delivery_or_404(db: Session, *, delivery_id: str, user_id: str) -> EmailDelivery:
    delivery = db.get(EmailDelivery, delivery_id)
    if delivery is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Email delivery not found."
        )
    get_owned_project_or_404(db, project_id=delivery.project_id, owner_id=user_id)
    if delivery.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to send this email.",
        )
    return delivery


def confirm_and_send_email(
    db: Session,
    *,
    delivery_id: str,
    user_id: str,
    req: EmailSendConfirmRequest,
    storage: StorageAdapter,
    settings: Settings,
    provider: EmailProviderAdapter,
) -> EmailDeliveryOut:
    """Send an email only after explicit user confirmation and duplicate/unknown-status guards."""
    if not req.confirm_send:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user confirmation (confirm_send=true) is required before sending.",
        )

    delivery = _get_owned_delivery_or_404(db, delivery_id=delivery_id, user_id=user_id)

    if delivery.status == "sent":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email has already been sent. Duplicate sends are blocked.",
        )
    if delivery.status == "sending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email send is currently in progress.",
        )
    if delivery.status == "unknown":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Previous send attempt status is unknown. Reconcile status before retrying "
                "to prevent duplicate delivery."
            ),
        )

    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Connect a Gmail account before sending.",
        )

    recipients = _validate_recipients(req.recipients)
    attachments = _load_attachments(
        db,
        project_id=delivery.project_id,
        attachment_ids=req.attachment_ids,
        storage=storage,
        settings=settings,
    )

    enc_secret = _encryption_secret(settings)
    access_token = decrypt_secret(conn.access_token_encrypted, enc_secret)
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Stored Gmail token is invalid. Reconnect your Gmail account.",
        )

    if conn.expires_at is not None:
        exp = (
            conn.expires_at.replace(tzinfo=UTC)
            if conn.expires_at.tzinfo is None
            else conn.expires_at
        )
        if exp <= utc_now():
            if not conn.refresh_token_encrypted:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Gmail authorization expired. Reconnect your Gmail account.",
                )
            refresh_token = decrypt_secret(conn.refresh_token_encrypted, enc_secret)
            if not refresh_token:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Gmail authorization expired. Reconnect your Gmail account.",
                )
            try:
                access_token, new_exp = provider.refresh_access_token(refresh_token=refresh_token)
            except EmailReauthorizationRequired as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=(
                        "Gmail authorization was revoked or expired. "
                        "Reconnect your Gmail account."
                    ),
                ) from exc
            except (EmailProviderUnavailable, httpx.HTTPError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Gmail is temporarily unavailable. Try sending again later.",
                ) from exc
            conn.access_token_encrypted = encrypt_secret(access_token, enc_secret)
            conn.expires_at = new_exp

    delivery.connected_email = conn.connected_email
    delivery.recipients_json = recipients
    delivery.subject = req.subject.strip()
    delivery.body = req.body.strip()
    delivery.attachment_ids_json = req.attachment_ids
    delivery.confirmed_at = utc_now()
    delivery.status = "sending"
    delivery.error_message = None
    db.commit()

    send_res = provider.send_message(
        access_token=access_token,
        sender_email=conn.connected_email,
        recipients=recipients,
        subject=delivery.subject,
        body=delivery.body,
        attachments=attachments,
    )

    delivery.status = send_res.status
    delivery.provider_message_id = send_res.provider_message_id
    delivery.error_message = send_res.error_message
    if send_res.status == "sent":
        delivery.sent_at = utc_now()
    delivery.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=user_id,
        action=f"email.send_{send_res.status}",
        object_type="email_delivery",
        object_id=delivery.id,
        metadata={
            "project_id": delivery.project_id,
            "recipient_count": len(recipients),
            "provider_message_id": send_res.provider_message_id,
        },
    )
    db.commit()
    db.refresh(delivery)
    return _to_delivery_out(delivery)


def reconcile_unknown_email(
    db: Session, *, delivery_id: str, user_id: str, req: EmailReconcileRequest
) -> EmailDeliveryOut:
    delivery = _get_owned_delivery_or_404(db, delivery_id=delivery_id, user_id=user_id)
    if delivery.status != "unknown":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only deliveries with 'unknown' status can be reconciled.",
        )

    delivery.status = req.resolution
    if req.resolution == "sent":
        delivery.sent_at = utc_now()
        delivery.provider_message_id = req.provider_message_id
        delivery.error_message = None
    else:
        delivery.error_message = req.note or "Marked failed after manual reconciliation."
    delivery.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=user_id,
        action="email.reconciled",
        object_type="email_delivery",
        object_id=delivery.id,
        metadata={"resolution": req.resolution},
    )
    db.commit()
    db.refresh(delivery)
    return _to_delivery_out(delivery)
