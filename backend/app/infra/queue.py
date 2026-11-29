import json
from collections.abc import Callable
from typing import Protocol
from uuid import uuid4

import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.entities import JobRecord


class JobQueue(Protocol):
    """Interface for asynchronous background job execution."""

    def enqueue(
        self,
        db: Session,
        *,
        user_id: str,
        project_id: str,
        job_type: str,
        target_id: str,
        idempotency_key: str | None = None,
        handler: Callable[[], dict[str, object]] | None = None,
    ) -> JobRecord: ...

    def dispatch_committed(self) -> None: ...


class LocalJobQueueAdapter:
    """In-process synchronous job queue adapter (used in isolated unit tests)."""

    def enqueue(
        self,
        db: Session,
        *,
        user_id: str,
        project_id: str,
        job_type: str,
        target_id: str,
        idempotency_key: str | None = None,
        handler: Callable[[], dict[str, object]] | None = None,
    ) -> JobRecord:
        if idempotency_key:
            existing = db.scalar(
                select(JobRecord).where(
                    JobRecord.user_id == user_id,
                    JobRecord.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                return existing

        job = JobRecord(
            id=str(uuid4()),
            user_id=user_id,
            project_id=project_id,
            job_type=job_type,
            target_id=target_id,
            status="queued",
            correlation_id=uuid4().hex[:16],
            idempotency_key=idempotency_key,
        )
        db.add(job)
        db.flush()

        if handler is not None:
            job.status = "processing"
            job.started_at = utc_now()
            try:
                result = handler()
                job.status = "completed"
                job.result_json = result
                job.completed_at = utc_now()
            except Exception as exc:
                job.status = "failed"
                job.error_message = str(exc)[:300]
                job.completed_at = utc_now()
            db.flush()

        return job

    def dispatch_committed(self) -> None:
        """No-op for synchronous in-process adapter."""


class RedisJobQueueAdapter:
    """Redis-backed worker queue adapter using RPUSH/BLPOP and DB job persistence."""

    def __init__(self, redis_url: str, queue_key: str = "aad:jobs") -> None:
        self.redis_url = redis_url
        self.queue_key = queue_key
        self.client: redis.Redis = redis.Redis.from_url(redis_url, decode_responses=True)
        self._pending_payloads: list[str] = []

    def ping(self) -> bool:
        try:
            return bool(self.client.ping())
        except redis.RedisError:
            return False

    def enqueue(
        self,
        db: Session,
        *,
        user_id: str,
        project_id: str,
        job_type: str,
        target_id: str,
        idempotency_key: str | None = None,
        handler: Callable[[], dict[str, object]] | None = None,
    ) -> JobRecord:
        del handler  # Executed out-of-process by app.worker
        if idempotency_key:
            existing = db.scalar(
                select(JobRecord).where(
                    JobRecord.user_id == user_id,
                    JobRecord.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                return existing

        job = JobRecord(
            id=str(uuid4()),
            user_id=user_id,
            project_id=project_id,
            job_type=job_type,
            target_id=target_id,
            status="queued",
            correlation_id=uuid4().hex[:16],
            idempotency_key=idempotency_key,
        )
        db.add(job)
        db.flush()

        payload = json.dumps(
            {
                "job_id": job.id,
                "job_type": job.job_type,
                "target_id": job.target_id,
                "project_id": job.project_id,
                "user_id": job.user_id,
                "correlation_id": job.correlation_id,
            }
        )
        self._pending_payloads.append(payload)
        return job

    def dispatch_committed(self) -> None:
        """Push queued job envelopes to Redis after the DB transaction commits."""
        if not self._pending_payloads:
            return
        payloads = list(self._pending_payloads)
        self._pending_payloads.clear()
        self.client.rpush(self.queue_key, *payloads)
