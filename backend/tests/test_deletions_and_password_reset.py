from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app.api.deps import get_password_reset_mailer
from app.core.config import Settings
from app.core.security import utc_now
from app.infra.db import create_db_engine
from app.models.entities import PasswordResetToken
from tests.conftest import register_and_get_headers


def test_project_deletion_authz_and_storage_cleanup(
    client: TestClient, test_settings: Settings
) -> None:
    alice = register_and_get_headers(client, email="delproj-alice@example.com")
    bob = register_and_get_headers(client, email="delproj-bob@example.com")

    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Temp Project"}).json()[
        "id"
    ]
    client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[("files", ("tasks.csv", b"Task,Points\nA,5\n", "text/csv"))],
    )
    ds_id = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()[0]["id"]
    client.post(
        f"/api/v1/projects/{proj_id}/dashboard/generate",
        headers=alice,
        json={"dataset_id": ds_id},
    )
    client.post(
        f"/api/v1/projects/{proj_id}/exports/xlsx",
        headers=alice,
        json={"dataset_ids": [ds_id]},
    )

    stored_before = list(test_settings.resolved_storage_dir.rglob("*"))
    assert any(p.is_file() for p in stored_before)

    # Another user cannot delete Alice's project
    assert client.delete(f"/api/v1/projects/{proj_id}", headers=bob).status_code == 403

    # Owner deletes project
    deleted = client.delete(f"/api/v1/projects/{proj_id}", headers=alice)
    assert deleted.status_code == 204

    assert client.get(f"/api/v1/projects/{proj_id}", headers=alice).status_code == 404
    assert client.get("/api/v1/projects", headers=alice).json() == []

    # Stored files and exports on disk are cleaned up
    stored_after = [p for p in test_settings.resolved_storage_dir.rglob("*") if p.is_file()]
    assert stored_after == []


def test_file_deletion_cleans_derived_dataset_and_preserves_siblings(
    client: TestClient, test_settings: Settings
) -> None:
    alice = register_and_get_headers(client, email="delfile-alice@example.com")
    bob = register_and_get_headers(client, email="delfile-bob@example.com")

    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Two Files"}).json()[
        "id"
    ]
    up = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[
            ("files", ("mistake.csv", b"Col,Val\nX,1\n", "text/csv")),
            ("files", ("keep.csv", b"Col,Val\nY,2\n", "text/csv")),
        ],
    ).json()["results"]

    mistake_id = up[0]["file"]["id"]
    keep_id = up[1]["file"]["id"]

    datasets_before = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    mistake_ds = next(d for d in datasets_before if d["source_file_id"] == mistake_id)

    # Generate dashboard pointing at mistake_ds
    client.post(
        f"/api/v1/projects/{proj_id}/dashboard/generate",
        headers=alice,
        json={"dataset_id": mistake_ds["id"]},
    )

    # Bob cannot delete Alice's file
    assert client.delete(f"/api/v1/files/{mistake_id}", headers=bob).status_code == 403

    # Alice deletes mistake.csv
    res = client.delete(f"/api/v1/files/{mistake_id}", headers=alice)
    assert res.status_code == 204

    remaining_files = client.get(f"/api/v1/projects/{proj_id}/files", headers=alice).json()
    assert [f["id"] for f in remaining_files] == [keep_id]

    remaining_ds = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    assert len(remaining_ds) == 1
    assert remaining_ds[0]["source_file_id"] == keep_id

    # Stale dashboard referencing only deleted dataset was removed cleanly
    assert client.get(f"/api/v1/projects/{proj_id}/dashboard", headers=alice).json() is None

    stored_files = [p for p in test_settings.resolved_storage_dir.rglob("*") if p.is_file()]
    assert len(stored_files) == 1
    assert stored_files[0].name.endswith("keep.csv")


def test_forgot_and_reset_password_flow_single_use_and_smtp_boundary(
    client: TestClient, test_settings: Settings
) -> None:
    register_and_get_headers(client, email="reset-me@example.com", password="OldPassword123!")

    # Unknown email must not leak whether account exists
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert unknown.json()["dev_reset_url"] is None

    # Valid email in local/test dev preview returns single-use dev link
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "reset-me@example.com"})
    assert forgot.status_code == 200
    data = forgot.json()
    assert data["delivery_mode"] == "dev_preview"
    assert data["dev_reset_url"] is not None

    token = parse_qs(urlparse(data["dev_reset_url"]).query)["token"][0]

    # DB stores only hashed token, never raw token
    engine = create_db_engine(test_settings)
    with engine.connect() as conn:
        rows = conn.execute(PasswordResetToken.__table__.select()).fetchall()
        assert len(rows) == 1
        assert rows[0].token_hash != token
    engine.dispose()

    # Reset password succeeds
    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "NewPassword456!"},
    )
    assert reset_resp.status_code == 200

    # Old password rejected; new password accepted
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "reset-me@example.com", "password": "OldPassword123!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "reset-me@example.com", "password": "NewPassword456!"},
        ).status_code
        == 200
    )

    # Reusing the same token must fail
    reuse = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "AnotherPassword789!"},
    )
    assert reuse.status_code == 400

    # When SMTP mailer is configured, email is sent and dev_reset_url is suppressed
    sent_emails: list[tuple[str, str]] = []

    class MockMailer:
        def send_password_reset(self, *, to_email: str, reset_url: str, ttl_minutes: int) -> None:
            del ttl_minutes
            sent_emails.append((to_email, reset_url))

    client.app.dependency_overrides[get_password_reset_mailer] = lambda: MockMailer()  # type: ignore[attr-defined]
    try:
        smtp_res = client.post(
            "/api/v1/auth/forgot-password", json={"email": "reset-me@example.com"}
        )
        assert smtp_res.status_code == 200
        assert smtp_res.json()["delivery_mode"] == "smtp"
        assert smtp_res.json()["dev_reset_url"] is None
        assert len(sent_emails) == 1
        assert sent_emails[0][0] == "reset-me@example.com"
    finally:
        client.app.dependency_overrides.pop(get_password_reset_mailer, None)  # type: ignore[attr-defined]

    # Expired token fails cleanly
    forgot2 = client.post("/api/v1/auth/forgot-password", json={"email": "reset-me@example.com"})
    token2 = parse_qs(urlparse(forgot2.json()["dev_reset_url"]).query)["token"][0]
    engine = create_db_engine(test_settings)
    with engine.begin() as conn:
        conn.execute(
            PasswordResetToken.__table__.update().values(
                expires_at=utc_now() - timedelta(minutes=1)
            )
        )
    engine.dispose()

    expired = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token2, "new_password": "ShouldFail999!"},
    )
    assert expired.status_code == 400
