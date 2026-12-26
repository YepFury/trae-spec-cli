from __future__ import annotations

import asyncio
import time
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import TaskStatus, TaskType
from app.core.logging import emit_alert
from app.core.utils import as_utc, utcnow
from app.db.models import TaskJob
from app.db.session import AsyncSessionLocal


async def enqueue_task(
    session: AsyncSession,
    task_type: str,
    target_type: str,
    target_id: str,
    idempotency_key: str,
    payload: dict | None = None,
    reset_failed: bool = False,
) -> TaskJob:
    existing = (
        await session.execute(select(TaskJob).where(TaskJob.idempotency_key == idempotency_key))
    ).scalar_one_or_none()
    if existing:
        if reset_failed and existing.status in (
            TaskStatus.FAILED.value,
            TaskStatus.SUCCEEDED.value,
        ):
            existing.status = TaskStatus.PENDING.value
            existing.attempts = 0
            existing.error_code = None
            existing.error_message = None
            existing.started_at = None
            existing.finished_at = None
            existing.available_at = utcnow()
            if payload is not None:
                existing.payload = payload
        return existing
    job = TaskJob(
        task_type=task_type,
        target_type=target_type,
        target_id=target_id,
        idempotency_key=idempotency_key,
        status=TaskStatus.PENDING.value,
        attempts=0,
        max_attempts=settings.task_max_attempts,
        payload=payload,
        available_at=utcnow(),
        created_at=utcnow(),
    )
    session.add(job)
    await session.flush()
    return job


async def _execute_handler(session: AsyncSession, job: TaskJob) -> None:
    from app.services_admin import cleanup_logs
    from app.services_documents import process_extract_knowledge, process_parse_document
    from app.services_papers import (
        process_generate_paper,
        process_generate_report,
        process_grade_attempt,
    )

    payload = job.payload if isinstance(job.payload, dict) else {}
    consent_tag = payload.get("consent_tag")
    handlers = {
        TaskType.PARSE_DOCUMENT.value: process_parse_document,
        TaskType.EXTRACT_KNOWLEDGE.value: process_extract_knowledge,
        TaskType.GENERATE_PAPER.value: process_generate_paper,
        TaskType.GRADE_ATTEMPT.value: process_grade_attempt,
        TaskType.GENERATE_REPORT.value: process_generate_report,
        TaskType.CLEANUP_LOGS.value: lambda s, tid, tag: cleanup_logs(s),
    }
    handler = handlers.get(job.task_type)
    if not handler:
        raise RuntimeError(f"unknown task type: {job.task_type}")
    await handler(session, job.target_id, consent_tag)


async def run_job(job_id: str) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(TaskJob, job_id)
        if not job or job.status != TaskStatus.PENDING.value:
            return
        job.status = TaskStatus.RUNNING.value
        job.attempts += 1
        job.started_at = utcnow()
        job.error_code = None
        job.error_message = None
        await session.commit()
        try:
            await _execute_handler(session, job)
            await session.commit()
        except Exception as exc:  # noqa: BLE001
            await session.rollback()
            job = await session.get(TaskJob, job_id)
            if not job:
                return
            job.error_code = "TASK_FAILED"
            job.error_message = str(exc)[:500]
            if job.attempts < job.max_attempts:
                job.status = TaskStatus.PENDING.value
                job.available_at = utcnow() + timedelta(seconds=1)
            else:
                job.status = TaskStatus.FAILED.value
                job.finished_at = utcnow()
            await session.commit()
            return
        job = await session.get(TaskJob, job_id)
        if job:
            job.status = TaskStatus.SUCCEEDED.value
            job.finished_at = utcnow()
            await session.commit()


async def run_pending_jobs(max_jobs: int = 50) -> int:
    """Run all pending jobs in FIFO order until none remain (or max_jobs processed)."""
    processed = 0
    while processed < max_jobs:
        async with AsyncSessionLocal() as session:
            job = (
                await session.execute(
                    select(TaskJob)
                    .where(TaskJob.status == TaskStatus.PENDING.value)
                    .order_by(TaskJob.created_at.asc(), TaskJob.id.asc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            job_id = job.id if job else None
        if not job_id:
            break
        await run_job(job_id)
        processed += 1
    return processed


async def recover_stuck_jobs() -> None:
    async with AsyncSessionLocal() as session:
        jobs = (
            (
                await session.execute(
                    select(TaskJob).where(TaskJob.status == TaskStatus.RUNNING.value)
                )
            )
            .scalars()
            .all()
        )
        now = utcnow()
        for job in jobs:
            started = as_utc(job.started_at)
            if started and (now - started) > timedelta(minutes=settings.task_stuck_minutes):
                job.status = TaskStatus.FAILED.value
                job.error_code = "TASK_STUCK"
                job.error_message = "任务执行超时"
                job.finished_at = now
        await session.commit()


async def check_queue_backlog() -> int:
    async with AsyncSessionLocal() as session:
        pending = (
            await session.execute(
                select(func.count())
                .select_from(TaskJob)
                .where(TaskJob.status == TaskStatus.PENDING.value)
            )
        ).scalar_one()
    threshold = int(settings.task_queue_alert_threshold or 20)
    if pending >= threshold:
        emit_alert("task_queue_backlog", f"pending tasks {pending} >= {threshold}", pending=pending)
    return int(pending)


async def run_periodic_maintenance() -> None:
    from app.services_papers import auto_submit_timed_out_attempts

    async with AsyncSessionLocal() as session:
        await auto_submit_timed_out_attempts(session)
        await session.commit()
    await check_queue_backlog()


async def worker_loop(stop_event: asyncio.Event) -> None:
    await recover_stuck_jobs()
    last_maintenance = 0.0
    while not stop_event.is_set():
        try:
            await run_pending_jobs(max_jobs=5)
            if time.monotonic() - last_maintenance >= 30:
                await run_periodic_maintenance()
                last_maintenance = time.monotonic()
        except Exception:  # pragma: no cover - worker resilience
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=0.5)
        except asyncio.TimeoutError:
            pass
