from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import serialize
from ..db import get_db
from ..deps import current_user, forbid_on_demo, owned_session, player_for, viewable_session
from ..models import Clip, PracticeSession, User
from .clips import delete_clip_data

router = APIRouter(prefix="/sessions", tags=["sessions"])


class NewSession(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    recorded_on: date
    camera_label: str = Field(default="side-on", max_length=60)
    player_id: str | None = None  # a coach adding a session to a player's library


@router.get("")
def list_sessions(player: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owner = player_for(db, user, player)
    rows = db.scalars(select(PracticeSession).where(PracticeSession.user_id == owner.id)
                      .order_by(PracticeSession.recorded_on.desc())).all()
    return [serialize.session(s) for s in rows]


@router.post("")
def create_session(body: NewSession, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owner = player_for(db, user, body.player_id)
    s = PracticeSession(user_id=owner.id, label=body.label.strip(), recorded_on=body.recorded_on.isoformat(),
                        camera_label=body.camera_label)
    db.add(s)
    db.commit()
    return serialize.session(s)


@router.get("/{session_id}")
def get_session(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = viewable_session(db, user, session_id)
    clips = db.scalars(select(Clip).where(Clip.session_id == s.id).order_by(Clip.created_at)).all()
    return {**serialize.session(s), "clips": [serialize.clip(c, s) for c in clips]}


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    forbid_on_demo(user)
    s = owned_session(db, user, session_id)
    for c in list(s.clips):
        delete_clip_data(db, c)
    db.delete(s)
    db.commit()
