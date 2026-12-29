"""Background worker: ``python -m shotrecall_api.worker``."""

from __future__ import annotations

import signal
import time

from .db import SessionLocal, init_db
from .jobs import claim, run

_stop = False


def _handle(*_):
    global _stop
    _stop = True


def main(poll_seconds: float = 1.0) -> None:
    init_db()
    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)
    print("shotrecall worker: waiting for jobs")
    while not _stop:
        with SessionLocal() as db:
            job = claim(db)
            if job is None:
                time.sleep(poll_seconds)
                continue
            print(f"job {job.id} clip {job.clip_id} attempt {job.attempts}")
            run(db, job)


if __name__ == "__main__":
    main()
