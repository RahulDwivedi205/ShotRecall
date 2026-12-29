"""Database tables.

Video files and pose tracks live in private storage; the database keeps
metadata, derived summaries (quality, events), feedback, notes and links.
Deleting a clip deletes everything derived from it.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _id() -> str:
    return uuid.uuid4().hex


def now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    handedness: Mapped[str] = mapped_column(String(1), default="R")
    role: Mapped[str] = mapped_column(String(10), default="player", server_default="player")  # player | coach
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CoachPlayer(Base):
    """A coach may see a player's library. Created when the player accepts an invite;
    either side can end it, and access stops at once."""

    __tablename__ = "coach_players"
    __table_args__ = (UniqueConstraint("coach_id", "player_id", name="uq_coach_player"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    coach_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CoachInvite(Base):
    """A squad invite link. Reusable until it expires or is revoked; only the token's hash is stored."""

    __tablename__ = "coach_invites"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    coach_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PracticeSession(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(120))
    recorded_on: Mapped[str] = mapped_column(String(10))  # ISO date
    camera_label: Mapped[str] = mapped_column(String(60), default="side-on")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    clips: Mapped[list["Clip"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class Clip(Base):
    __tablename__ = "clips"
    __table_args__ = (UniqueConstraint("user_id", "content_sha256", name="uq_clip_user_content"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    content_sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    # pending_upload -> queued -> processing -> ready | rejected | failed
    status: Mapped[str] = mapped_column(String(20), default="pending_upload", index=True)
    stroke_tag: Mapped[str | None] = mapped_column(String(20))  # manual tag: evaluation only, never a model input
    video_key: Mapped[str | None] = mapped_column(String(255))
    playback_key: Mapped[str | None] = mapped_column(String(255))
    pose_key: Mapped[str | None] = mapped_column(String(255))
    fps: Mapped[float | None] = mapped_column(Float)
    n_frames: Mapped[int | None] = mapped_column(Integer)
    aspect: Mapped[float | None] = mapped_column(Float)
    quality: Mapped[dict | None] = mapped_column(JSON)
    events: Mapped[dict | None] = mapped_column(JSON)
    plant_override: Mapped[int | None] = mapped_column(Integer)  # manual correction of the foot plant
    model_version: Mapped[str | None] = mapped_column(String(80))
    error: Mapped[str | None] = mapped_column(Text)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    session: Mapped[PracticeSession] = relationship(back_populates="clips")

    @property
    def plant_frame(self) -> int | None:
        if self.plant_override is not None:
            return self.plant_override
        return (self.events or {}).get("plant_frame")


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="index")
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)  # queued|running|done|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint("user_id", "query_clip_id", "match_clip_id", name="uq_feedback_pair"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    query_clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"))
    match_clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(20))  # irrelevant | useful
    method: Mapped[str] = mapped_column(String(4), default="B")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Comparison(Base):
    __tablename__ = "comparisons"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    query_clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"))
    match_clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(4), default="B")
    sync_offset: Mapped[int] = mapped_column(Integer, default=0)  # manual sync correction, match frames
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    notes: Mapped[list["Note"]] = relationship(cascade="all, delete-orphan", order_by="Note.frame")


class Note(Base):
    __tablename__ = "notes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    comparison_id: Mapped[str] = mapped_column(ForeignKey("comparisons.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"))
    frame: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    author: Mapped[User] = relationship(lazy="joined")


class ReviewLink(Base):
    __tablename__ = "review_links"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    comparison_id: Mapped[str] = mapped_column(ForeignKey("comparisons.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    show_video: Mapped[bool] = mapped_column(Boolean, default=False)  # skeleton-only by default
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class UsageEvent(Base):
    """Product instrumentation, e.g. time from opening a search to the third comparison."""

    __tablename__ = "usage_events"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PilotParticipant(Base):
    """A teammate in the manual pilot (brief, page 2). Owned by whoever runs the pilot."""

    __tablename__ = "pilot_participants"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    first_method: Mapped[str] = mapped_column(String(12))  # manual | shotrecall, alternated
    returned: Mapped[bool | None] = mapped_column(Boolean)  # sent a fresh session within 7 days?
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    trials: Mapped[list["PilotTrial"]] = relationship(cascade="all, delete-orphan", order_by="PilotTrial.created_at")


class PilotTrial(Base):
    """One timed attempt to find three comparable clips."""

    __tablename__ = "pilot_trials"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    participant_id: Mapped[str] = mapped_column(ForeignKey("pilot_participants.id", ondelete="CASCADE"), index=True)
    method: Mapped[str] = mapped_column(String(12))  # manual | shotrecall
    seconds: Mapped[float] = mapped_column(Float)
    changed_practice: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Blob(Base):
    """File storage inside the database, for hosts without a persistent disk."""

    __tablename__ = "blobs"
    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
