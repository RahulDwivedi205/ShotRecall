"""Seed the demo account with one synthetic batter: ``python -m shotrecall_api.seed``.

The demo clips are SYNTHETIC pose tracks (no video). The UI labels them so.
"""

from __future__ import annotations

import argparse
import collections

from shotrecall_ml import synthetic
from sqlalchemy import select

from . import index, jobs
from .config import get_settings
from .db import SessionLocal, init_db
from .models import Clip, CoachPlayer, Comparison, Note, PilotParticipant, PracticeSession, UsageEvent, User
from .routers.clips import delete_clip_data
from .security import hash_password
from .storage import get_storage, save_pose

DEMO_PASSWORD = "shotrecall-demo"


def seed(player: str = "P1", seed_value: int = 7, reset: bool = True) -> User:
    init_db()
    tracks, metas = synthetic.generate(seed=seed_value)
    mine = [m for m in metas if m.player_id == player]
    if not mine:
        raise SystemExit(f"no synthetic player {player}")
    storage = get_storage()
    with SessionLocal() as db:
        email = get_settings().demo_email
        user = db.scalar(select(User).where(User.email == email))
        if user and reset:
            # A clean demo: no leftover usage events or pilot records from earlier visits.
            for model in (UsageEvent, PilotParticipant):
                for row in db.scalars(select(model).where(model.user_id == user.id)):
                    db.delete(row)
            for s in db.scalars(select(PracticeSession).where(PracticeSession.user_id == user.id)):
                for c in list(s.clips):
                    delete_clip_data(db, c)
                db.delete(s)
            db.commit()
        if user is None:
            user = User(email=email, name="Demo batter", password_hash=hash_password(DEMO_PASSWORD))
            db.add(user)
        user.handedness = mine[0].handedness
        db.commit()

        sessions: dict[str, PracticeSession] = {}
        counters: dict[tuple[str, str], int] = collections.defaultdict(int)
        pending: list[tuple[Clip, synthetic.ClipMeta]] = []
        for m in mine:
            if m.session_id not in sessions:
                s = PracticeSession(user_id=user.id, label=f"Net practice {m.session_index:02d}",
                                    recorded_on=m.recorded_on, camera_label=f"side-on, {m.camera_side} side")
                db.add(s)
                db.flush()
                sessions[m.session_id] = s
            counters[(m.session_id, m.stroke)] += 1
            clip = Clip(user_id=user.id, session_id=sessions[m.session_id].id, synthetic=True,
                        title=f"{m.stroke.capitalize()} {counters[(m.session_id, m.stroke)]:02d}",
                        content_sha256=f"synthetic-{seed_value}-{m.clip_id}".ljust(64, "0")[:64],
                        stroke_tag=m.stroke, status="queued")
            db.add(clip)
            db.flush()
            clip.pose_key = f"poses/{user.id}/{clip.id}.npz"
            pending.append((clip, m))
        db.commit()  # release the write lock before storage writes (database storage uses its own session)
        for clip, m in pending:
            save_pose(storage, clip.pose_key, tracks[m.clip_id], m.fps, synthetic.ASPECT)
        for clip, _ in pending:
            jobs.enqueue(db, clip)
        n = jobs.run_pending(db, limit=10_000)
        ready = db.scalars(select(Clip.status).where(Clip.user_id == user.id)).all()
        print(f"seeded {len(mine)} synthetic clips for {email} ({n} indexed): {collections.Counter(ready)}")
        _seed_coach(db, user)
        return user


def _seed_coach(db, player: User) -> None:
    """A demo coach who coaches the demo batter, with two notes on the featured comparison."""
    email = get_settings().demo_coach_email
    coach = db.scalar(select(User).where(User.email == email))
    if coach is None:
        coach = User(email=email, name="Coach Demo", role="coach", password_hash=hash_password(DEMO_PASSWORD))
        db.add(coach)
        db.flush()
    if not db.scalar(select(CoachPlayer).where(CoachPlayer.coach_id == coach.id, CoachPlayer.player_id == player.id)):
        db.add(CoachPlayer(coach_id=coach.id, player_id=player.id))
    featured = db.scalar(
        select(Clip).join(PracticeSession, Clip.session_id == PracticeSession.id)
        .where(Clip.user_id == player.id, Clip.status == "ready", Clip.stroke_tag == "drive")
        .order_by(PracticeSession.recorded_on.desc(), Clip.title))
    pool = db.scalars(select(Clip).where(Clip.user_id == player.id, Clip.status == "ready",
                                         Clip.session_id != featured.session_id)).all()
    best = index.search(featured, list(pool), player.handedness, "B", 1)[0]
    match = db.get(Clip, best.clip_id)
    cmp = Comparison(user_id=player.id, query_clip_id=featured.id, match_clip_id=match.id, method="B")
    db.add(cmp)
    db.flush()
    plant = featured.plant_frame or 0
    db.add_all([
        Note(comparison_id=cmp.id, user_id=coach.id, clip_id=featured.id, frame=plant,
             body="Front foot lands a touch later here, so the hands start down before the base is set."),
        Note(comparison_id=cmp.id, user_id=coach.id, clip_id=match.id, frame=match.plant_frame or 0,
             body="This is the shape we want: head over the front knee as the bat comes through."),
    ])
    db.commit()
    print(f"demo coach {email} coaches {player.email}, with notes on one comparison")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--player", default="P1")
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args()
    seed(a.player, a.seed)
