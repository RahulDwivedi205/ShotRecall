from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import Clip, Comparison, PracticeSession, User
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


def forbid_on_demo(user: User) -> None:
    """The demo account is shared by every visitor: nobody may break it for the next one."""
    if user.email == get_settings().demo_email:
        raise HTTPException(403, "The shared demo account can't upload or delete clips or change its settings. "
                                 "Create your own account to try that.")
