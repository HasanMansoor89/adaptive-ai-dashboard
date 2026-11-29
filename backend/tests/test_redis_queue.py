from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_storage
from app.core.config import Settings, get_settings
from app.infra.db import Base, create_db_engine, get_db
from app.infra.queue import RedisJobQueueAdapter
from app.infra.storage import LocalPrivateStorageAdapter
from app.main import create_app
from app.worker import process_next_job
from tests.conftest import register_and_get_headers


@pytest.fixture()
def redis_queue_key() -> Generator[str]:
    key = f"aad:test_jobs:{uuid4().hex}"
    client = redis.Redis.from_url("redis://localhost:6379/0", decode_responses=True)
    assert client.ping() is True
    yield key
    client.delete(key)


def test_redis_worker_processes_queued_upload_and_reprocess_and_idempotency(
    tmp_path: Path, redis_queue_key: str
) -> None:
    db_file = tmp_path / "redis_test.db"
    storage_dir = tmp_path / "redis_storage"
    settings = Settings(
        app_env="test",
        secret_key="redis-test-secret",
        database_url=f"sqlite:///{db_file.as_posix()}",
        storage_dir=str(storage_dir),
        job_queue_backend="redis",
        redis_url="redis://localhost:6379/0",
        redis_queue_key=redis_queue_key,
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

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_storage] = lambda: storage

    with TestClient(app) as client:
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "queue": "redis"}

        headers = register_and_get_headers(client, email="redis-user@example.com")
        proj_id = client.post(
            "/api/v1/projects", headers=headers, json={"name": "Redis Pipeline"}
        ).json()["id"]

        csv_bytes = b"Sprint,Story,Status,Points\nS1,Redis Queue,Done,5\n"
        up = client.post(
            f"/api/v1/projects/{proj_id}/files",
            headers=headers,
            files=[("files", ("tasks.csv", csv_bytes, "text/csv"))],
        )
        assert up.status_code == 201, up.text
        item = up.json()["results"][0]
        assert item["accepted"] is True
        file_id = item["file"]["id"]
        job_id = item["job_id"]

        # Before worker consumes, job & file are queued in DB and payload is in Redis
        assert item["file"]["status"] == "queued"
        assert client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()["status"] == "queued"

        r_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
        assert r_client.llen(redis_queue_key) == 1

        # Idempotent re-enqueue with same idempotency_key must not add a second Redis message
        me_id = client.get("/api/v1/auth/me", headers=headers).json()["id"]
        with TestingSessionLocal() as db:
            adapter = RedisJobQueueAdapter(settings.redis_url, redis_queue_key)
            dup_job = adapter.enqueue(
                db,
                user_id=me_id,
                project_id=proj_id,
                job_type="file_extraction",
                target_id=file_id,
                idempotency_key=f"upload:{file_id}",
            )
            adapter.dispatch_committed()
            assert dup_job.id == job_id
        assert r_client.llen(redis_queue_key) == 1

        # Run one worker pop -> processes extraction and marks job + file completed
        processed = process_next_job(
            r_client, redis_queue_key, TestingSessionLocal, storage, timeout_seconds=2
        )
        assert processed is True
        assert r_client.llen(redis_queue_key) == 0

        job_after = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
        assert job_after["status"] == "completed"
        assert len(job_after["result_json"]["datasets_created"]) == 1

        file_after = client.get(f"/api/v1/files/{file_id}", headers=headers).json()
        assert file_after["status"] == "completed"

        datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=headers).json()
        assert len(datasets) == 1
        assert datasets[0]["row_count"] == 1

        # Reprocess pushes a fresh job to Redis; if storage file missing, worker records failure
        storage.delete(
            next(storage.base_dir.rglob("*.csv")).relative_to(storage.base_dir).as_posix()
        )
        reproc = client.post(f"/api/v1/files/{file_id}/reprocess", headers=headers)
        assert reproc.status_code == 200
        assert reproc.json()["status"] == "queued"

        processed_fail = process_next_job(
            r_client, redis_queue_key, TestingSessionLocal, storage, timeout_seconds=2
        )
        assert processed_fail is True
        file_failed = client.get(f"/api/v1/files/{file_id}", headers=headers).json()
        assert file_failed["status"] == "failed"
        assert file_failed["error_message"] is not None

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
