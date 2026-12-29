from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import jobs, serialize
from ..config import get_settings
from ..db import get_db
from ..deps import current_user, forbid_on_demo
from ..models import Clip, PracticeSession, User
from ..security import hash_password, issue_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class SignUp(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+$")
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=200)
    handedness: str = Field(default="R", pattern="^[LR]$")
    role: str = Field(default="player", pattern="^(player|coach)$")


class Login(BaseModel):
    email: str
    password: str


class Profile(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    handedness: str | None = Field(default=None, pattern="^[LR]$")


def _session(u: User) -> dict:
    return {"token": issue_token(u.id), "user": serialize.user(u)}


@router.post("/signup")
def signup(body: SignUp, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    u = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password),
             handedness=body.handedness, role=body.role)
    db.add(u)
    db.commit()
    return _session(u)


@router.post("/login")
def login(body: Login, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if u is None or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Email or password is wrong.")
    return _session(u)


@router.post("/demo")
def demo(role: str = "player", db: Session = Depends(get_db)):
    """Sign in to the seeded demo batter, or (role=coach) to the demo coach who coaches them."""
    s = get_settings()
    email = s.demo_coach_email if role == "coach" else s.demo_email
    if db.scalar(select(User).where(User.email == email)) is None:
        raise HTTPException(404, "The demo account is not seeded. Run: python -m shotrecall_api.seed")
    if role == "coach":
        return _session(db.scalar(select(User).where(User.email == email)))
    u = db.scalar(select(User).where(User.email == s.demo_email))
    # The brief's demo starts on a preloaded drive from the latest session.
    featured = db.scalar(
        select(Clip.id).join(PracticeSession, Clip.session_id == PracticeSession.id)
        .where(Clip.user_id == u.id, Clip.status == "ready", Clip.stroke_tag == "drive")
        .order_by(PracticeSession.recorded_on.desc(), Clip.title)
    )
    return {**_session(u), "featured_clip_id": featured}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return serialize.user(user)


@router.patch("/me")
def update_me(body: Profile, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.name is not None:
        user.name = body.name.strip()
    reindex = 0
    if body.handedness is not None and body.handedness != user.handedness:
        forbid_on_demo(user)
        # Canonical poses, foot-plant sides and features all depend on the batting hand.
        user.handedness = body.handedness
        db.commit()
        for clip in db.scalars(select(Clip).where(Clip.user_id == user.id, Clip.status.in_(("ready", "rejected")))):
            jobs.enqueue(db, clip)
            reindex += 1
        if get_settings().jobs_inline:
            jobs.run_pending(db)
    db.commit()
    return {**serialize.user(user), "reindexing": reindex}
