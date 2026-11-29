from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.auth import UtcDatetime


class GmailIntegrationStatusOut(BaseModel):
    configured: bool
    connected: bool
    connected_email: str | None = None
    scopes: list[str] = Field(default_factory=list)
    redirect_uri: str


class GmailConnectUrlOut(BaseModel):
    authorize_url: str


class EmailDraftRequest(BaseModel):
    recipients: list[str] = Field(min_length=1, max_length=20)
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=20000)
    attachment_ids: list[str] = Field(default_factory=list)


class EmailSendConfirmRequest(BaseModel):
    confirm_send: bool
    recipients: list[str] = Field(min_length=1, max_length=20)
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=20000)
    attachment_ids: list[str] = Field(default_factory=list)


class EmailReconcileRequest(BaseModel):
    resolution: Literal["sent", "failed"]
    provider_message_id: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=300)


class EmailDeliveryOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    project_id: str
    provider: str
    connected_email: str
    recipients: list[str]
    subject: str
    body: str
    attachment_ids: list[str]
    status: str
    provider_message_id: str | None
    error_message: str | None
    confirmed_at: UtcDatetime | None
    sent_at: UtcDatetime | None
    created_at: UtcDatetime
    updated_at: UtcDatetime
