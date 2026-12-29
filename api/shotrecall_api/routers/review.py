from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import serialize
from ..db import get_db
from ..models import Clip, Comparison, ReviewLink, UsageEvent, now
from ..security import hash_link_token
from .comparisons import full

router = APIRouter(prefix="/review", tags=["review"])


def _resolve(db: Session, token: str) -> tuple[ReviewLink, Comparison]:
    link = db.scalar(select(ReviewLink).where(ReviewLink.token_hash == hash_link_token(token)))
    if link is None or link.revoked_at is not None:
        raise HTTPException(404, "This review link was revoked or never existed.")
    expires = link.expires_at if link.expires_at.tzinfo else link.expires_at.replace(tzinfo=now().tzinfo)
    if expires < now():
        raise HTTPException(410, "This review link has expired. Ask the batter for a new one.")
    cmp = db.get(Comparison, link.comparison_id)
    if cmp is None:
        raise HTTPException(404, "The clips behind this link were deleted.")
    return link, cmp


@router.get("/{token}")
def review(token: str, db: Session = Depends(get_db)):
    """Read-only view of one comparison for a coach or teammate. No account needed."""
    link, cmp = _resolve(db, token)
    db.add(UsageEvent(user_id=None, kind="review_opened", payload={"comparison": cmp.id}))
    db.commit()
    data = full(db, cmp, show_video=link.show_video)
    data["read_only"] = True
    data["expires_at"] = link.expires_at.isoformat()
    return data


@router.get("/{token}/pose/{clip_id}")
def review_pose(token: str, clip_id: str, db: Session = Depends(get_db)):
    _, cmp = _resolve(db, token)
    if clip_id not in (cmp.query_clip_id, cmp.match_clip_id):
        raise HTTPException(404)
    return serialize.pose(db.get(Clip, clip_id))
