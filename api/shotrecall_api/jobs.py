"""A job queue on the main database.

Postgres claims jobs with ``FOR UPDATE SKIP LOCKED`` so several workers can run
safely; SQLite (dev) has a single writer anyway. Jobs are idempotent: a retry
overwrites the same derived files, and a clip never has two open jobs.
"""

from __future__ import annotations

import traceback
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Clip, Job, now

STALE_AFTER = timedelta(minutes=10)


def enqueue(db: Session, clip: Clip, kind: str = "index") -> Job:
    open_job = db.scalar(select(Job).where(Job.clip_id == clip.id, Job.kind == kind, Job.status.in_(("queued", "running"))))
    if open_job:
        return open_job
    job = Job(clip_id=clip.id, kind=kind)
    clip.status = "queued"
    clip.error = None
    db.add(job)
    db.commit()
    return job


def claim(db: Session) -> Job | None:
    """Take the oldest runnable job, or a running one whose worker died."""
    t = now()
    q = (
        select(Job)
        .where(
            ((Job.status == "queued") & (Job.run_after <= t))
            | ((Job.status == "running") & (Job.locked_at < t - STALE_AFTER))
        )
        .order_by(Job.created_at)
        .limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        q = q.with_for_update(skip_locked=True)
    job = db.scalar(q)
    if job is None:
        return None
    job.status = "running"
    job.locked_at = t
    job.attempts += 1
    db.commit()
    return job


def run(db: Session, job: Job) -> None:
    from .pipeline import index_clip

    clip = db.get(Clip, job.clip_id)
    if clip is None:  # clip deleted while queued
        job.status = "done"
        db.commit()
        return
    clip.status = "processing"
    db.commit()
    try:
        index_clip(db, clip)
        job.status = "done"
        job.model_version = clip.model_version
        job.error = None
    except Exception as exc:  # noqa: BLE001 - the job records any failure
        job.error = f"{type(exc).__name__}: {exc}"
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            clip.status = "failed"
            clip.error = job.error
        else:
            job.status = "queued"
            job.run_after = now() + timedelta(seconds=5 * 2 ** job.attempts)
            clip.status = "queued"
        traceback.print_exc()
    db.commit()


def run_pending(db: Session, limit: int = 100) -> int:
    """Drain the queue in-process (dev and tests)."""
    n = 0
    while n < limit and (job := claim(db)) is not None:
        run(db, job)
        n += 1
    return n
