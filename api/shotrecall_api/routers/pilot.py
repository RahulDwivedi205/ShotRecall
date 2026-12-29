"""The manual pilot from the brief: timed searches, alternated order, and the return rule."""

from __future__ import annotations

import statistics
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import PilotParticipant, PilotTrial, UsageEvent, User

router = APIRouter(prefix="/pilot", tags=["pilot"])
RETURN_TARGET = 3  # of 5: fewer returning players means interview before adding features
PILOT_SIZE = 5


class NewParticipant(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ParticipantUpdate(BaseModel):
    returned: bool | None = None


class NewTrial(BaseModel):
    participant_id: str
    method: str = Field(pattern="^(manual|shotrecall)$")
    seconds: float = Field(gt=0, le=3600)
    changed_practice: bool = False
    note: str | None = Field(default=None, max_length=1000)


def _owned(db: Session, user: User, pid: str) -> PilotParticipant:
    p = db.get(PilotParticipant, pid)
    if p is None or p.user_id != user.id:
        raise HTTPException(404, "Participant not found.")
    return p


def app_time_to_three(db: Session, user_id: str) -> list[float]:
    """Seconds from opening a search to opening the third comparison for that query (app-measured).

    Each new search for a query restarts its clock, so a search revisited days
    later is timed from that visit, not from the first one.
    """
    events = db.scalars(select(UsageEvent).where(
        UsageEvent.user_id == user_id, UsageEvent.kind.in_(("search_opened", "comparison_opened")))
        .order_by(UsageEvent.created_at)).all()
    started: dict[str, object] = {}
    count: dict[str, int] = defaultdict(int)
    out: list[float] = []
    for e in events:
        q = (e.payload or {}).get("query")
        if not q:
            continue
        if e.kind == "search_opened":
            started[q], count[q] = e.created_at, 0
        elif q in started:
            count[q] += 1
            if count[q] == 3:
                out.append((e.created_at - started[q]).total_seconds())
    return out


def _median(xs: list[float]) -> float | None:
    return round(statistics.median(xs), 1) if xs else None


@router.get("")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    people = db.scalars(select(PilotParticipant).where(PilotParticipant.user_id == user.id)
                        .order_by(PilotParticipant.created_at)).all()
    by_method: dict[str, list[float]] = {"manual": [], "shotrecall": []}
    changed = 0
    for p in people:
        for t in p.trials:
            by_method[t.method].append(t.seconds)
            changed += t.changed_practice
    returned = sum(1 for p in people if p.returned)
    decided = sum(1 for p in people if p.returned is not None)
    if decided < PILOT_SIZE:
        rule = f"Waiting: {decided} of {PILOT_SIZE} players have a 7-day return recorded."
    elif returned < RETURN_TARGET:
        rule = f"Only {returned} of {decided} returned with new footage. Interview them before adding features."
    else:
        rule = f"{returned} of {decided} returned with new footage. Carry on building."
    manual, app = _median(by_method["manual"]), _median(by_method["shotrecall"])
    return {
        "participants": [{
            "id": p.id, "name": p.name, "first_method": p.first_method, "returned": p.returned,
            "trials": [{"id": t.id, "method": t.method, "seconds": t.seconds, "changed_practice": t.changed_practice,
                        "note": t.note} for t in p.trials],
        } for p in people],
        "summary": {
            "median_seconds_manual": manual,
            "median_seconds_shotrecall": app,
            "speedup": round(manual / app, 1) if manual and app else None,
            "trials": {k: len(v) for k, v in by_method.items()},
            "changed_practice": changed,
            "returned": returned,
            "decision_rule": rule,
            "app_measured_time_to_three": _median(app_time_to_three(db, user.id)),
        },
        "next_first_method": "manual" if len(people) % 2 == 0 else "shotrecall",
    }


@router.post("/participants")
def add_participant(body: NewParticipant, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = len(db.scalars(select(PilotParticipant.id).where(PilotParticipant.user_id == user.id)).all())
    p = PilotParticipant(user_id=user.id, name=body.name.strip(), first_method="manual" if n % 2 == 0 else "shotrecall")
    db.add(p)
    db.commit()
    return {"id": p.id, "first_method": p.first_method}


@router.patch("/participants/{pid}")
def update_participant(pid: str, body: ParticipantUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _owned(db, user, pid)
    p.returned = body.returned
    db.commit()
    return {"id": p.id, "returned": p.returned}


@router.delete("/participants/{pid}", status_code=204)
def delete_participant(pid: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, user, pid))
    db.commit()


@router.post("/trials")
def add_trial(body: NewTrial, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _owned(db, user, body.participant_id)
    t = PilotTrial(participant_id=p.id, method=body.method, seconds=round(body.seconds, 1),
                   changed_practice=body.changed_practice, note=body.note)
    db.add(t)
    db.commit()
    return {"id": t.id}


@router.delete("/trials/{tid}", status_code=204)
def delete_trial(tid: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(PilotTrial, tid)
    if t is None:
        raise HTTPException(404)
    _owned(db, user, t.participant_id)
    db.delete(t)
    db.commit()
