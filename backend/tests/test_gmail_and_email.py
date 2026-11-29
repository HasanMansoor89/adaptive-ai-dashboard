from collections.abc import Generator
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_email_provider, get_storage
from app.core.config import Settings, get_settings
from app.infra.db import Base, create_db_engine, get_db
from app.infra.email import EmailProviderAdapter, GmailEmailProvider
from app.infra.storage import LocalPrivateStorageAdapter
from app.main import create_app
from app.models.entities import OAuthConnection
from tests.conftest import register_and_get_headers


def _make_mock_gmail_transport(
    *,
    send_status_code: int = 200,
    send_response_id: str = "gmail-msg-001",
    send_calls: list[dict[str, object]] | None = None,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            return httpx.Response(
                200,
                json={
                    "access_token": "mock-access-token",
                    "refresh_token": "mock-refresh-token",
                    "expires_in": 3600,
                    "scope": "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/userinfo.email",
                },
            )
        if url.startswith("https://www.googleapis.com/oauth2/v2/userinfo"):
            return httpx.Response(200, json={"email": "sender@example.com"})
        if url.startswith("https://oauth2.googleapis.com/revoke"):
            return httpx.Response(200, json={})
        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/messages/send"):
            if send_calls is not None:
                send_calls.append({"url": url})
            if send_status_code >= 500:
                return httpx.Response(send_status_code, json={"error": "upstream timeout"})
            return httpx.Response(200, json={"id": send_response_id})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _build_gmail_test_client(
    tmp_path: Path, transport: httpx.MockTransport, *, configured: bool = True
) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "gmail.db"
    settings = Settings(
        app_env="test",
        secret_key="gmail-test-secret",
        token_encryption_key="gmail-test-encryption-key",
        database_url=f"sqlite:///{db_file.as_posix()}",
        storage_dir=str(tmp_path / "storage"),
        job_queue_backend="local",
        google_client_id="client-id-123" if configured else "",
        google_client_secret="client-secret-456" if configured else "",
        google_redirect_uri="http://localhost:8000/api/v1/integrations/gmail/callback",
        frontend_url="http://localhost:3000",
    )
    engine = create_db_engine(settings)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=engine)
    storage = LocalPrivateStorageAdapter(settings.resolved_storage_dir)

    app = create_app(settings)

    def override_get_db() -> Generator[Session]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_provider() -> EmailProviderAdapter:
        return GmailEmailProvider(
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            redirect_uri=settings.google_redirect_uri,
            transport=transport,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_email_provider] = override_provider
    return TestClient(app), TestingSessionLocal


def test_gmail_oauth_flow_confirmation_and_duplicate_send_prevention(tmp_path: Path) -> None:
    send_calls: list[dict[str, object]] = []
    transport = _make_mock_gmail_transport(send_calls=send_calls)
    client, SessionMaker = _build_gmail_test_client(tmp_path, transport)

    with client:
        alice = register_and_get_headers(client, email="alice-mail@example.com")
        bob = register_and_get_headers(client, email="bob-mail@example.com")

        # Initially configured=True, connected=False
        st = client.get("/api/v1/integrations/gmail/status", headers=alice).json()
        assert st["configured"] is True
        assert st["connected"] is False

        # Start OAuth flow and simulate Google callback with valid signed state
        connect_res = client.get("/api/v1/integrations/gmail/connect", headers=alice)
        assert connect_res.status_code == 200
        auth_url = connect_res.json()["authorize_url"]
        state_val = parse_qs(urlparse(auth_url).query)["state"][0]

        cb = client.get(
            f"/api/v1/integrations/gmail/callback?code=auth-code-1&state={state_val}",
            follow_redirects=False,
        )
        assert cb.status_code == 302
        assert "gmail_connected=1" in cb.headers["location"]

        # Tampered state must be rejected
        bad_cb = client.get(
            "/api/v1/integrations/gmail/callback?code=auth-code-1&state=bad.state",
            follow_redirects=False,
        )
        assert bad_cb.status_code == 400

        # Token stored encrypted in DB, never returned in status API
        with SessionMaker() as db:
            conn = db.query(OAuthConnection).first()
            assert conn is not None
            assert "mock-access-token" not in conn.access_token_encrypted

        st_after = client.get("/api/v1/integrations/gmail/status", headers=alice).json()
        assert st_after["connected"] is True
        assert st_after["connected_email"] == "sender@example.com"

        # Create project, upload CSV, export XLSX to attach
        proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Mail Proj"}).json()[
            "id"
        ]
        client.post(
            f"/api/v1/projects/{proj_id}/files",
            headers=alice,
            files=[("files", ("data.csv", b"Task,Points\nOne,5\n", "text/csv"))],
        )
        ds_id = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()[0]["id"]
        exp = client.post(
            f"/api/v1/projects/{proj_id}/exports/xlsx",
            headers=alice,
            json={"dataset_ids": [ds_id]},
        ).json()

        # Draft creation does NOT send any email
        draft = client.post(
            f"/api/v1/projects/{proj_id}/emails/draft",
            headers=alice,
            json={
                "recipients": ["lead@example.com"],
                "subject": "Weekly Status",
                "body": "Attached is the aligned workbook.",
                "attachment_ids": [exp["id"]],
            },
        )
        assert draft.status_code == 201
        delivery_id = draft.json()["id"]
        assert draft.json()["status"] == "draft"
        assert len(send_calls) == 0

        # Sending without confirm_send=True is blocked
        unconfirmed = client.post(
            f"/api/v1/emails/{delivery_id}/send",
            headers=alice,
            json={
                "confirm_send": False,
                "recipients": ["lead@example.com"],
                "subject": "Weekly Status",
                "body": "Attached is the aligned workbook.",
                "attachment_ids": [exp["id"]],
            },
        )
        assert unconfirmed.status_code == 400
        assert len(send_calls) == 0

        # Another user cannot send Alice's email
        assert (
            client.post(
                f"/api/v1/emails/{delivery_id}/send",
                headers=bob,
                json={
                    "confirm_send": True,
                    "recipients": ["lead@example.com"],
                    "subject": "Weekly Status",
                    "body": "Hijack",
                    "attachment_ids": [],
                },
            ).status_code
            == 403
        )

        # Confirmed send succeeds and prevents duplicate resend
        sent = client.post(
            f"/api/v1/emails/{delivery_id}/send",
            headers=alice,
            json={
                "confirm_send": True,
                "recipients": ["lead@example.com"],
                "subject": "Weekly Status",
                "body": "Attached is the aligned workbook.",
                "attachment_ids": [exp["id"]],
            },
        )
        assert sent.status_code == 200
        assert sent.json()["status"] == "sent"
        assert sent.json()["provider_message_id"] == "gmail-msg-001"
        assert len(send_calls) == 1

        dup_send = client.post(
            f"/api/v1/emails/{delivery_id}/send",
            headers=alice,
            json={
                "confirm_send": True,
                "recipients": ["lead@example.com"],
                "subject": "Weekly Status",
                "body": "Attached is the aligned workbook.",
                "attachment_ids": [exp["id"]],
            },
        )
        assert dup_send.status_code == 409
        assert len(send_calls) == 1

        # Disconnect revokes and clears connection
        disc = client.delete("/api/v1/integrations/gmail", headers=alice)
        assert disc.status_code == 204
        assert (
            client.get("/api/v1/integrations/gmail/status", headers=alice).json()["connected"]
            is False
        )


def test_unknown_provider_status_blocks_blind_retry_until_reconciled(tmp_path: Path) -> None:
    transport = _make_mock_gmail_transport(send_status_code=503)
    client, _ = _build_gmail_test_client(tmp_path, transport)

    with client:
        alice = register_and_get_headers(client, email="unknown-status@example.com")
        auth_url = client.get("/api/v1/integrations/gmail/connect", headers=alice).json()[
            "authorize_url"
        ]
        state_val = parse_qs(urlparse(auth_url).query)["state"][0]
        client.get(
            f"/api/v1/integrations/gmail/callback?code=c1&state={state_val}",
            follow_redirects=False,
        )
        proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Retry"}).json()[
            "id"
        ]
        delivery_id = client.post(
            f"/api/v1/projects/{proj_id}/emails/draft",
            headers=alice,
            json={"recipients": ["ops@example.com"], "subject": "S", "body": "B"},
        ).json()["id"]

        res = client.post(
            f"/api/v1/emails/{delivery_id}/send",
            headers=alice,
            json={
                "confirm_send": True,
                "recipients": ["ops@example.com"],
                "subject": "S",
                "body": "B",
            },
        )
        assert res.status_code == 200
        assert res.json()["status"] == "unknown"

        # Blind retry is blocked with 409
        blind_retry = client.post(
            f"/api/v1/emails/{delivery_id}/send",
            headers=alice,
            json={
                "confirm_send": True,
                "recipients": ["ops@example.com"],
                "subject": "S",
                "body": "B",
            },
        )
        assert blind_retry.status_code == 409

        # Reconcile as failed, then status updates cleanly
        reconciled = client.post(
            f"/api/v1/emails/{delivery_id}/reconcile",
            headers=alice,
            json={"resolution": "failed", "note": "Confirmed not delivered in Sent folder."},
        )
        assert reconciled.status_code == 200
        assert reconciled.json()["status"] == "failed"
