from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_storage
from app.core.config import Settings, get_settings
from app.infra.db import Base, create_db_engine, get_db
from app.infra.storage import LocalPrivateStorageAdapter, StorageAdapter
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test.db"
    storage_dir = tmp_path / "storage"
    return Settings(
        app_env="test",
        secret_key="test-secret-key-for-hmac-verification",
        database_url=f"sqlite:///{db_file.as_posix()}",
        storage_dir=str(storage_dir),
        job_queue_backend="local",
        max_upload_bytes=1024 * 1024,  # 1 MB in tests for fast size limit testing
        max_files_per_project=15,
        upload_rate_limit_per_minute=20,
    )


@pytest.fixture()
def client(test_settings: Settings) -> Generator[TestClient]:
    engine = create_db_engine(test_settings)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=engine)

    app = create_app(test_settings)

    def override_get_db() -> Generator[Session]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings() -> Settings:
        return test_settings

    def override_get_storage() -> StorageAdapter:
        return LocalPrivateStorageAdapter(test_settings.resolved_storage_dir)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    app.dependency_overrides[get_storage] = override_get_storage

    with TestClient(app) as test_client:
        yield test_client

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def register_and_get_headers(
    client: TestClient,
    *,
    email: str,
    full_name: str = "Test User",
    password: str = "StrongPass123!",
) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
