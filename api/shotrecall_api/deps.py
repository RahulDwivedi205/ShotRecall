from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import Clip, CoachPlayer, Comparison, PracticeSession, User
from .security import read_token


def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    token = authorization.removeprefix("Bearer ").strip()
    user_id = read_token(token) if token else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def owned_session(db: Session, user: User, session_id: str) -> PracticeSession:
    s = db.get(PracticeSession, session_id)
    if s is None or s.user_id != user.id:
        raise HTTPException(404, "Session not found.")
    return s


def owned_clip(db: Session, user: User, clip_id: str) -> Clip:
    c = db.get(Clip, clip_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Clip not found.")
    return c


def owned_comparison(db: Session, user: User, comparison_id: str) -> Comparison:
    c = db.get(Comparison, comparison_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Comparison not found.")
    return c


def can_view(db: Session, viewer: User, owner_id: str) -> bool:
    """A player sees their own library; a coach sees the libraries of players who accepted them."""
    if viewer.id == owner_id:
        return True
    return db.scalar(select(CoachPlayer.id).where(CoachPlayer.coach_id == viewer.id,
                                                  CoachPlayer.player_id == owner_id)) is not None


def player_for(db: Session, viewer: User, player_id: str | None) -> User:
    """The batter whose library a request is about: the viewer, or one of their players."""
    if not player_id or player_id == viewer.id:
        return viewer
    player = db.get(User, player_id)
    if player is None or not can_view(db, viewer, player.id):
        raise HTTPException(404, "Player not found.")
    return player


def viewable_session(db: Session, user: User, session_id: str) -> PracticeSession:
    s = db.get(PracticeSession, session_id)
    if s is None or not can_view(db, user, s.user_id):
        raise HTTPException(404, "Session not found.")
    return s


def viewable_clip(db: Session, user: User, clip_id: str) -> Clip:
    c = db.get(Clip, clip_id)
    if c is None or not can_view(db, user, c.user_id):
        raise HTTPException(404, "Clip not found.")
    return c


def viewable_comparison(db: Session, user: User, comparison_id: str) -> Comparison:
    c = db.get(Comparison, comparison_id)
    if c is None or not can_view(db, user, c.user_id):
        raise HTTPException(404, "Comparison not found.")
    return c


def is_demo(user: User) -> bool:
    s = get_settings()
    return user.email in (s.demo_email, s.demo_coach_email)


def forbid_on_demo(user: User) -> None:
    """The demo accounts are shared by every visitor: nobody may break them for the next one."""
    if is_demo(user):
        raise HTTPException(403, "The shared demo account can't upload or delete clips or change its settings. "
                                 "Create your own account to try that.")
