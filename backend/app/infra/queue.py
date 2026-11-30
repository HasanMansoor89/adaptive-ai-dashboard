import json
import logging
from collections.abc import Callable
from typing import Protocol
from uuid import uuid4

import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.entities import JobRecord

logger = logging.getLogger("aad.queue")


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

    def dispatch_committed(self, db: Session | None = None) -> None: ...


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

    def dispatch_committed(self, db: Session | None = None) -> None:
        """No-op for synchronous in-process adapter."""
        del db


class RedisJobQueueAdapter:
    """Redis-backed worker queue adapter with durable DB outbox fallback."""

    def __init__(self, redis_url: str, queue_key: str = "aad:jobs") -> None:
        self.redis_url = redis_url
        self.queue_key = queue_key
        self.client: redis.Redis = redis.Redis.from_url(redis_url, decode_responses=True)
        self._pending_jobs: list[tuple[str, str]] = []

    def ping(self) -> bool:
        try:
            return bool(self.client.ping())
        except redis.RedisError:
            return False

    @staticmethod
    def _build_payload(job: JobRecord) -> str:
        return json.dumps(
            {
                "job_id": job.id,
                "job_type": job.job_type,
                "target_id": job.target_id,
                "project_id": job.project_id,
                "user_id": job.user_id,
                "correlation_id": job.correlation_id,
            }
        )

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
            dispatched_at=None,
        )
        db.add(job)
        db.flush()

        self._pending_jobs.append((job.id, self._build_payload(job)))
        return job

    def dispatch_committed(self, db: Session | None = None) -> None:
        """Push committed job envelopes to Redis with outbox recovery on transient failures."""
        pending_ids = {job_id for job_id, _ in self._pending_jobs}
        jobs_to_send: list[tuple[str, str]] = list(self._pending_jobs)
        self._pending_jobs.clear()

        if db is not None:
            undispatched = db.scalars(
                select(JobRecord)
                .where(JobRecord.status == "queued", JobRecord.dispatched_at.is_(None))
                .order_by(JobRecord.created_at.asc())
            ).all()
            for row in undispatched:
                if row.id not in pending_ids:
                    jobs_to_send.append((row.id, self._build_payload(row)))
                    pending_ids.add(row.id)

        if not jobs_to_send:
            return

        payloads = [payload for _, payload in jobs_to_send]
        dispatched = False
        for attempt in range(2):
            try:
                self.client.rpush(self.queue_key, *payloads)
                dispatched = True
                break
            except redis.RedisError as exc:
                if attempt == 1:
                    logger.warning(
                        "Redis dispatch failed (%s); %d queued job(s) kept in outbox for recovery.",
                        type(exc).__name__,
                        len(jobs_to_send),
                    )

        if dispatched and db is not None:
            now = utc_now()
            sent_ids = [job_id for job_id, _ in jobs_to_send]
            rows = db.scalars(select(JobRecord).where(JobRecord.id.in_(sent_ids))).all()
            for row in rows:
                if row.dispatched_at is None:
                    row.dispatched_at = now
            db.commit()
