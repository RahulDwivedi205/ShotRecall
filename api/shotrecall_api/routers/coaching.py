"""Coaches and players.

A coach shares one invite link with their squad. Each player who opens it and
accepts gives that coach access to their library: viewing, searching,
comparing, notes and uploading into their sessions. Deleting clips and making
share links stay with the player. Either side can end the link at any time.
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import current_user, forbid_on_demo, is_demo
from ..models import Clip, CoachInvite, CoachPlayer, Comparison, Note, PracticeSession, User, now
from ..security import hash_link_token, new_link_token

router = APIRouter(tags=["coaching"])


class NewInvite(BaseModel):
    days: int = Field(default=14, ge=1, le=60)


def _coach(user: User) -> User:
    if user.role != "coach":
        raise HTTPException(403, "Only coach accounts can do this.")
    return user


def _invite(inv: CoachInvite, token: str | None = None) -> dict:
    return {"id": inv.id, "url": f"{get_settings().web_origins[0]}/join/{token}" if token else None,
            "uses": inv.uses, "expires_at": inv.expires_at.isoformat(), "revoked": inv.revoked_at is not None}


def _active(inv: CoachInvite | None) -> bool:
    if inv is None or inv.revoked_at is not None:
        return False
    exp = inv.expires_at if inv.expires_at.tzinfo else inv.expires_at.replace(tzinfo=now().tzinfo)
    return exp > now()


# ---- coach side ----------------------------------------------------------------

@router.post("/coach/invites")
def create_invite(body: NewInvite, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A link for the whole squad. Shown once; only its hash is stored."""
    _coach(user)
    if is_demo(user):
        raise HTTPException(403, "The demo coach can't invite players: anyone who joined would be visible to every "
                                 "visitor. Create a coach account to invite your squad.")
    token, token_hash = new_link_token()
    inv = CoachInvite(coach_id=user.id, token_hash=token_hash, expires_at=now() + timedelta(days=body.days))
    db.add(inv)
    db.commit()
    return _invite(inv, token)


@router.get("/coach/invites")
def list_invites(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _coach(user)
    rows = db.scalars(select(CoachInvite).where(CoachInvite.coach_id == user.id).order_by(CoachInvite.created_at.desc()))
    return [_invite(r) for r in rows if _active(r)]


@router.delete("/coach/invites/{invite_id}")
def revoke_invite(invite_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    inv = db.get(CoachInvite, invite_id)
    if inv is None or inv.coach_id != user.id:
        raise HTTPException(404, "Invite not found.")
    inv.revoked_at = inv.revoked_at or now()
    db.commit()
    return _invite(inv)


@router.get("/coach/players")
def list_players(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _coach(user)
    out = []
    for link, p in db.execute(select(CoachPlayer, User).join(User, CoachPlayer.player_id == User.id)
                              .where(CoachPlayer.coach_id == user.id).order_by(User.name)).all():
        counts = dict(db.execute(select(Clip.status, func.count()).where(Clip.user_id == p.id)
                                 .group_by(Clip.status)).all())
        last = db.scalar(select(PracticeSession).where(PracticeSession.user_id == p.id)
                         .order_by(PracticeSession.recorded_on.desc()))
        out.append({
            "id": p.id, "name": p.name, "handedness": p.handedness, "since": link.created_at.isoformat(),
            "clips": sum(counts.values()), "ready": counts.get("ready", 0),
            "sessions": db.scalar(select(func.count()).select_from(PracticeSession)
                                  .where(PracticeSession.user_id == p.id)),
            "last_session": {"label": last.label, "recorded_on": last.recorded_on} if last else None,
        })
    return out


@router.get("/coach/players/{player_id}")
def get_player(player_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(User, player_id)
    if p is None or not db.scalar(select(CoachPlayer.id).where(CoachPlayer.coach_id == user.id,
                                                               CoachPlayer.player_id == player_id)):
        raise HTTPException(404, "Player not found.")
    return {"id": p.id, "name": p.name, "handedness": p.handedness}


@router.delete("/coach/players/{player_id}", status_code=204)
def drop_player(player_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    forbid_on_demo(user)
    _unlink(db, coach_id=user.id, player_id=player_id)


# ---- player side ---------------------------------------------------------------

@router.get("/invites/{token}")
def read_invite(token: str, db: Session = Depends(get_db)):
    """What the join page shows before the player decides. No sign-in needed."""
    inv = db.scalar(select(CoachInvite).where(CoachInvite.token_hash == hash_link_token(token)))
    if not _active(inv):
        raise HTTPException(404, "This invite link has expired or was withdrawn. Ask your coach for a new one.")
    return {"coach": db.get(User, inv.coach_id).name, "expires_at": inv.expires_at.isoformat()}


@router.post("/invites/{token}/accept")
def accept_invite(token: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    inv = db.scalar(select(CoachInvite).where(CoachInvite.token_hash == hash_link_token(token)))
    if not _active(inv):
        raise HTTPException(404, "This invite link has expired or was withdrawn. Ask your coach for a new one.")
    forbid_on_demo(user)
    if inv.coach_id == user.id:
        raise HTTPException(422, "This is your own invite link. Send it to your players.")
    exists = db.scalar(select(CoachPlayer).where(CoachPlayer.coach_id == inv.coach_id, CoachPlayer.player_id == user.id))
    if exists is None:
        db.add(CoachPlayer(coach_id=inv.coach_id, player_id=user.id))
        inv.uses += 1
        db.commit()
    return {"coach": db.get(User, inv.coach_id).name, "already": exists is not None}


@router.get("/me/coaches")
def my_coaches(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(CoachPlayer, User).join(User, CoachPlayer.coach_id == User.id)
                      .where(CoachPlayer.player_id == user.id).order_by(User.name)).all()
    return [{"id": c.id, "name": c.name, "since": link.created_at.isoformat()} for link, c in rows]


@router.delete("/me/coaches/{coach_id}", status_code=204)
def remove_coach(coach_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The player ends a coach's access. Their notes stay on the player's comparisons."""
    forbid_on_demo(user)
    _unlink(db, coach_id=coach_id, player_id=user.id)


@router.get("/me/notes")
def notes_from_others(limit: int = 10, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Latest notes coaches pinned on this player's comparisons."""
    rows = db.execute(
        select(Note, Comparison).join(Comparison, Note.comparison_id == Comparison.id)
        .where(Comparison.user_id == user.id, Note.user_id != user.id)
        .order_by(Note.created_at.desc()).limit(min(max(limit, 1), 50))
    ).all()
    titles = {c.id: c.title for c in db.scalars(select(Clip).where(
        Clip.id.in_({cid for _, cmp in rows for cid in (cmp.query_clip_id, cmp.match_clip_id)})))}
    return [{"id": n.id, "body": n.body, "frame": n.frame, "author": n.author.name if n.author else None,
             "created_at": n.created_at.isoformat(), "comparison_id": cmp.id,
             "clips": [titles.get(cmp.query_clip_id), titles.get(cmp.match_clip_id)]} for n, cmp in rows]


def _unlink(db: Session, coach_id: str, player_id: str) -> None:
    link = db.scalar(select(CoachPlayer).where(CoachPlayer.coach_id == coach_id, CoachPlayer.player_id == player_id))
    if link is None:
        raise HTTPException(404, "Not linked.")
    db.delete(link)
    db.commit()
