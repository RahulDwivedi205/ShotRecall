from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import index, serialize
from ..config import get_settings
from ..db import get_db
from ..deps import current_user, owned_comparison, viewable_clip, viewable_comparison
from ..models import Clip, Comparison, Note, ReviewLink, User, now
from ..security import new_link_token

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


class NewComparison(BaseModel):
    query_clip_id: str
    match_clip_id: str
    method: str = Field(default="B", pattern="^[ABC]$")


class SyncUpdate(BaseModel):
    sync_offset: int = Field(ge=-300, le=300)


class NewNote(BaseModel):
    clip_id: str
    frame: int = Field(ge=0)
    body: str = Field(min_length=1, max_length=2000)


class NewLink(BaseModel):
    days: int = Field(default=7, ge=1, le=30)
    show_video: bool = False


def full(db: Session, cmp: Comparison, show_video: bool = True, viewer: User | None = None) -> dict:
    """A comparison belongs to the batter; their coaches read it and add notes to it too."""
    q, m = db.get(Clip, cmp.query_clip_id), db.get(Clip, cmp.match_clip_id)
    batter = db.get(User, cmp.user_id)
    return serialize.comparison(cmp, q, m, index.alignment(q, m, batter.handedness), show_video,
                                viewer.id if viewer else None)


def _link(link: ReviewLink, token: str | None = None) -> dict:
    s = get_settings()
    return {
        "id": link.id,
        "url": f"{s.web_origins[0]}/r/{token}" if token else None,
        "show_video": link.show_video,
        "expires_at": link.expires_at.isoformat(),
        "revoked": link.revoked_at is not None,
    }


@router.post("")
def create(body: NewComparison, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q, m = viewable_clip(db, user, body.query_clip_id), viewable_clip(db, user, body.match_clip_id)
    if q.user_id != m.user_id:
        raise HTTPException(422, "Both clips must come from the same batter.")
    if q.id == m.id:
        raise HTTPException(422, "Pick two different clips.")
    if q.status != "ready" or m.status != "ready":
        raise HTTPException(409, "Both clips must be indexed first.")
    cmp = db.scalar(select(Comparison).where(Comparison.user_id == q.user_id, Comparison.query_clip_id == q.id,
                                             Comparison.match_clip_id == m.id))
    if cmp is None:
        cmp = Comparison(user_id=q.user_id, query_clip_id=q.id, match_clip_id=m.id, method=body.method)
        db.add(cmp)
        db.commit()
    return {"id": cmp.id}


@router.get("/{comparison_id}")
def get(comparison_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return full(db, viewable_comparison(db, user, comparison_id), viewer=user)


@router.patch("/{comparison_id}")
def set_sync(comparison_id: str, body: SyncUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cmp = viewable_comparison(db, user, comparison_id)
    cmp.sync_offset = body.sync_offset
    db.commit()
    return {"sync_offset": cmp.sync_offset}


@router.post("/{comparison_id}/notes")
def add_note(comparison_id: str, body: NewNote, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cmp = viewable_comparison(db, user, comparison_id)
    if body.clip_id not in (cmp.query_clip_id, cmp.match_clip_id):
        raise HTTPException(422, "Notes must be pinned to one of the two clips.")
    clip = db.get(Clip, body.clip_id)
    if clip.n_frames is not None and body.frame >= clip.n_frames:
        raise HTTPException(422, "That frame is past the end of the clip.")
    n = Note(comparison_id=cmp.id, user_id=user.id, clip_id=body.clip_id, frame=body.frame, body=body.body.strip())
    db.add(n)
    db.commit()
    db.refresh(n)
    return serialize.note(n, user.id)


@router.delete("/{comparison_id}/notes/{note_id}", status_code=204)
def delete_note(comparison_id: str, note_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cmp = viewable_comparison(db, user, comparison_id)
    n = db.get(Note, note_id)
    if n is None or n.comparison_id != cmp.id:
        raise HTTPException(404, "Note not found.")
    if user.id not in (n.user_id, cmp.user_id):
        raise HTTPException(403, "Only the note's author or the batter can delete it.")
    db.delete(n)
    db.commit()


@router.get("/{comparison_id}/links")
def list_links(comparison_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cmp = owned_comparison(db, user, comparison_id)
    rows = db.scalars(select(ReviewLink).where(ReviewLink.comparison_id == cmp.id).order_by(ReviewLink.created_at.desc()))
    return [_link(r) for r in rows]


@router.post("/{comparison_id}/links")
def create_link(comparison_id: str, body: NewLink, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A read-only review link. The token is shown once; only its hash is stored."""
    cmp = owned_comparison(db, user, comparison_id)
    token, token_hash = new_link_token()
    link = ReviewLink(comparison_id=cmp.id, token_hash=token_hash, show_video=body.show_video,
                      expires_at=now() + timedelta(days=body.days))
    db.add(link)
    db.commit()
    return _link(link, token)


@router.delete("/{comparison_id}/links/{link_id}")
def revoke_link(comparison_id: str, link_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cmp = owned_comparison(db, user, comparison_id)
    link = db.get(ReviewLink, link_id)
    if link is None or link.comparison_id != cmp.id:
        raise HTTPException(404, "Link not found.")
    link.revoked_at = link.revoked_at or now()
    db.commit()
    return _link(link)
