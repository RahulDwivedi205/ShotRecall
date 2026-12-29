from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import index, serialize
from ..db import get_db
from ..deps import current_user, viewable_clip
from ..models import Clip, Feedback, UsageEvent, User

router = APIRouter(tags=["search"])


class FeedbackIn(BaseModel):
    query_clip_id: str
    match_clip_id: str
    label: str = Field(pattern="^(irrelevant|useful)$")
    method: str = Field(default="B", pattern="^[ABC]$")


@router.get("/methods")
def methods():
    return index.available_methods()


@router.get("/clips/{clip_id}/similar")
def similar(clip_id: str, method: str = Query("B", pattern="^[ABC]$"), k: int = Query(5, ge=1, le=20),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The k closest ready clips from the batter's OTHER sessions.

    Excluded: the query, clips from the same session, duplicates of the query's
    file, and anything the batter marked irrelevant for this query.

    A batter's first upload is usually one nets session (the first real clips were
    all seven from one evening), so until another session has indexed clips the
    search ranks the same session instead, with scope "same_session".
    """
    q = viewable_clip(db, user, clip_id)  # the player's own clip, or a coach looking at a player's
    if q.status != "ready":
        raise HTTPException(409, "This clip is not indexed yet." if q.status != "rejected" else (q.error or "Rejected."))
    if method == "C" and index.ranker() is None:
        raise HTTPException(409, "No trained ranker is available.")

    irrelevant = set(db.scalars(select(Feedback.match_clip_id).where(
        Feedback.user_id == user.id, Feedback.query_clip_id == q.id, Feedback.label == "irrelevant")))
    candidates = db.scalars(select(Clip).where(
        Clip.user_id == q.user_id, Clip.status == "ready", Clip.id != q.id,
        Clip.content_sha256 != q.content_sha256)).all()
    other = [c for c in candidates if c.session_id != q.session_id]
    scope = "other_sessions" if other else "same_session"
    pool = [c for c in (other or candidates) if c.id not in irrelevant]

    batter = user if q.user_id == user.id else db.get(User, q.user_id)
    results = index.search(q, pool, batter.handedness, method, k)
    by_id = {c.id: c for c in pool}
    useful = set(db.scalars(select(Feedback.match_clip_id).where(
        Feedback.user_id == user.id, Feedback.query_clip_id == q.id, Feedback.label == "useful")))
    db.add(UsageEvent(user_id=user.id, kind="search", payload={"query": q.id, "method": method, "k": k}))
    db.commit()
    return {
        "query": serialize.clip(q),
        "method": method,
        "scope": scope,
        "searched": len(pool),
        "hidden_as_irrelevant": len(irrelevant),
        "results": [
            {"rank": r.rank, "distance": round(r.distance, 4), "marked_useful": r.clip_id in useful,
             "clip": serialize.clip(by_id[r.clip_id], with_media=False)}
            for r in results
        ],
    }


@router.post("/feedback")
def give_feedback(body: FeedbackIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Mark a match irrelevant (hidden from this query) or useful. Both become ranker training pairs."""
    q = viewable_clip(db, user, body.query_clip_id)
    m = viewable_clip(db, user, body.match_clip_id)
    if q.user_id != m.user_id:
        raise HTTPException(422, "Both clips must come from the same batter.")
    row = db.scalar(select(Feedback).where(Feedback.user_id == user.id, Feedback.query_clip_id == body.query_clip_id,
                                           Feedback.match_clip_id == body.match_clip_id))
    if row is None:
        row = Feedback(user_id=user.id, query_clip_id=body.query_clip_id, match_clip_id=body.match_clip_id)
        db.add(row)
    row.label, row.method = body.label, body.method
    db.commit()
    return {"id": row.id, "label": row.label}


@router.delete("/feedback", status_code=204)
def undo_feedback(query_clip_id: str, match_clip_id: str, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    row = db.scalar(select(Feedback).where(Feedback.user_id == user.id, Feedback.query_clip_id == query_clip_id,
                                           Feedback.match_clip_id == match_clip_id))
    if row:
        db.delete(row)
        db.commit()
