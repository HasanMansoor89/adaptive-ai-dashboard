import base64
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Protocol
from urllib.parse import urlencode

import httpx

from app.core.security import utc_now

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/userinfo.email",
]


@dataclass
class OAuthTokenResult:
    access_token: str
    refresh_token: str | None
    expires_at: datetime | None
    connected_email: str
    scopes: list[str]


@dataclass
class EmailAttachment:
    filename: str
    mime_type: str
    content: bytes


@dataclass
class EmailSendResult:
    status: str  # "sent" | "failed" | "unknown"
    provider_message_id: str | None = None
    error_message: str | None = None


class EmailProviderError(Exception):
    """Base error for failures returned by an email provider."""


class EmailReauthorizationRequired(EmailProviderError):
    """Raised when a stored refresh token is no longer authorized."""


class EmailProviderUnavailable(EmailProviderError):
    """Raised when a provider request fails for a retryable or malformed response."""


class EmailProviderAdapter(Protocol):
    """Replaceable email provider boundary (Gmail first; Microsoft Graph later)."""

    provider_name: str

    def build_authorize_url(self, *, state: str) -> str: ...

    def exchange_code(self, *, code: str) -> OAuthTokenResult: ...

    def refresh_access_token(self, *, refresh_token: str) -> tuple[str, datetime | None]: ...

    def revoke_token(self, *, token: str) -> None: ...

    def send_message(
        self,
        *,
        access_token: str,
        sender_email: str,
        recipients: list[str],
        subject: str,
        body: str,
        attachments: list[EmailAttachment],
    ) -> EmailSendResult: ...


class GmailEmailProvider:
    """Google Cloud OAuth 2.0 + Gmail REST API provider adapter."""

    provider_name = "gmail"
    _AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    _TOKEN_URL = "https://oauth2.googleapis.com/token"
    _USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
    _REVOKE_URL = "https://oauth2.googleapis.com/revoke"
    _SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=15.0, transport=self.transport)

    def build_authorize_url(self, *, state: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(GMAIL_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{self._AUTH_URL}?{urlencode(params)}"

    def exchange_code(self, *, code: str) -> OAuthTokenResult:
        with self._client() as client:
            token_resp = client.post(
                self._TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_resp.raise_for_status()
            token_data = token_resp.json()
            access_token = str(token_data["access_token"])
            refresh_token = token_data.get("refresh_token")
            expires_in = token_data.get("expires_in")
            expires_at = (
                utc_now() + timedelta(seconds=int(expires_in))
                if isinstance(expires_in, (int, float))
                else None
            )
            raw_scope = str(token_data.get("scope", ""))
            scopes = raw_scope.split() if raw_scope else list(GMAIL_SCOPES)

            profile_resp = client.get(
                self._USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            profile_resp.raise_for_status()
            email_addr = str(profile_resp.json()["email"])

        return OAuthTokenResult(
            access_token=access_token,
            refresh_token=str(refresh_token) if refresh_token else None,
            expires_at=expires_at,
            connected_email=email_addr,
            scopes=scopes,
        )

    def refresh_access_token(self, *, refresh_token: str) -> tuple[str, datetime | None]:
        try:
            with self._client() as client:
                resp = client.post(
                    self._TOKEN_URL,
                    data={
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                )
            if resp.is_error:
                try:
                    body = resp.json()
                except ValueError:
                    body = None
                error_code = body.get("error") if isinstance(body, dict) else None
                if error_code == "invalid_grant":
                    raise EmailReauthorizationRequired
                raise EmailProviderUnavailable

            data = resp.json()
            if not isinstance(data, dict):
                raise EmailProviderUnavailable
            access_token = data.get("access_token")
            if not isinstance(access_token, str) or not access_token:
                raise EmailProviderUnavailable
            expires_in = data.get("expires_in")
            expires_at = (
                utc_now() + timedelta(seconds=int(expires_in))
                if isinstance(expires_in, (int, float))
                else None
            )
            return access_token, expires_at
        except EmailProviderError:
            raise
        except httpx.HTTPError as exc:
            raise EmailProviderUnavailable from exc
        except (TypeError, ValueError) as exc:
            raise EmailProviderUnavailable from exc

    def revoke_token(self, *, token: str) -> None:
        with self._client() as client:
            # Best-effort revoke; caller always deletes local connection record
            client.post(self._REVOKE_URL, params={"token": token})

    def send_message(
        self,
        *,
        access_token: str,
        sender_email: str,
        recipients: list[str],
        subject: str,
        body: str,
        attachments: list[EmailAttachment],
    ) -> EmailSendResult:
        msg = EmailMessage()
        msg["To"] = ", ".join(recipients)
        msg["From"] = sender_email
        msg["Subject"] = subject
        msg.set_content(body)

        for att in attachments:
            maintype, _, subtype = att.mime_type.partition("/")
            msg.add_attachment(
                att.content,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=att.filename,
            )

        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

        try:
            with self._client() as client:
                resp = client.post(
                    self._SEND_URL,
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={"raw": raw_b64},
                )
            if 200 <= resp.status_code < 300:
                data = resp.json()
                return EmailSendResult(
                    status="sent",
                    provider_message_id=str(data.get("id", "")) or None,
                )
            if resp.status_code >= 500:
                return EmailSendResult(
                    status="unknown",
                    error_message=f"Gmail server returned {resp.status_code}; status unknown.",
                )
            return EmailSendResult(
                status="failed",
                error_message=f"Gmail rejected send ({resp.status_code}).",
            )
        except httpx.TimeoutException:
            return EmailSendResult(
                status="unknown",
                error_message="Request to Gmail timed out; delivery status unknown.",
            )
        except httpx.HTTPError as exc:
            return EmailSendResult(
                status="failed",
                error_message=f"Network error contacting Gmail: {type(exc).__name__}",
            )
