import json
import logging
from typing import Any

import redis
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.security import utc_now
from app.infra.db import SessionLocal, init_db
from app.infra.storage import LocalPrivateStorageAdapter, StorageAdapter
from app.models.entities import JobRecord, SourceFile
from app.services.datasets import extract_source_file
from app.services.files import build_vision_adapter

logger = logging.getLogger("aad.worker")


def execute_job(db: Session, storage: StorageAdapter, job_id: str) -> JobRecord | None:
    """Load a queued JobRecord from DB and execute it deterministically."""
    job = db.get(JobRecord, job_id)
    if job is None:
        logger.warning("Job %s not found in database; skipping.", job_id)
        return None
    if job.status in {"completed", "processing"}:
        return job

    job.status = "processing"
    job.started_at = utc_now()
    db.commit()

    try:
        if job.job_type in {"file_extraction", "file_reprocess"}:
            source_file = db.get(SourceFile, job.target_id)
            if source_file is None:
                raise ValueError(f"SourceFile '{job.target_id}' not found.")
            source_file.status = "processing"
            db.commit()

            settings = get_settings()
            datasets = extract_source_file(
                db,
                source_file=source_file,
                storage=storage,
                actor_user_id=job.user_id,
                vision_adapter=build_vision_adapter(settings),
            )
            job.status = "completed"
            job.result_json = {
                "file_id": source_file.id,
                "datasets_created": [d.id for d in datasets],
                "file_status": source_file.status,
            }
            job.error_message = None
            job.completed_at = utc_now()
            db.commit()
        else:
            raise ValueError(f"Unsupported job_type '{job.job_type}'.")
    except Exception as exc:
        db.rollback()
        failed_job = db.get(JobRecord, job_id)
        if failed_job is not None:
            failed_job.status = "failed"
            failed_job.error_message = str(exc)[:300]
            failed_job.completed_at = utc_now()
            source_file = db.get(SourceFile, failed_job.target_id)
            if source_file is not None:
                source_file.status = "failed"
                source_file.error_message = str(exc)[:300]
            db.commit()
            return failed_job
    return job


def process_next_job(
    redis_client: redis.Redis,
    queue_key: str,
    session_factory: sessionmaker[Session],
    storage: StorageAdapter,
    *,
    timeout_seconds: int = 2,
) -> bool:
    """Block for at most timeout_seconds on Redis BLPOP and execute one job if available."""
    try:
        popped: Any = redis_client.blpop([queue_key], timeout=timeout_seconds)
    except redis.exceptions.TimeoutError:
        return False
    if not popped:
        return False

    _, raw_payload = popped
    try:
        payload = json.loads(raw_payload)
        job_id = str(payload["job_id"])
    except Exception:
        logger.error("Malformed Redis job payload ignored.")
        return False

    with session_factory() as db:
        execute_job(db, storage, job_id)
    return True


def run_worker() -> None:
    """Run continuous Redis worker loop."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    settings = get_settings()
    init_db()
    storage = LocalPrivateStorageAdapter(settings.resolved_storage_dir)
    client = redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=15,
    )
    client.ping()
    logger.info(
        "Worker connected to Redis (%s), listening on '%s'.",
        settings.redis_url,
        settings.redis_queue_key,
    )

    try:
        while True:
            process_next_job(
                client,
                settings.redis_queue_key,
                SessionLocal,
                storage,
                timeout_seconds=5,
            )
    except KeyboardInterrupt:
        logger.info("Worker shutting down cleanly.")


if __name__ == "__main__":
    run_worker()
