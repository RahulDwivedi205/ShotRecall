import hashlib
from pathlib import PurePosixPath

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from shotrecall_ml import __version__ as ml_version
from shotrecall_ml.capture import capture_advice
from shotrecall_ml.features import extract_features
from shotrecall_ml.skeleton import BONES, JOINTS

from .. import index, jobs, pipeline, serialize
from ..config import get_settings
from ..db import get_db
from ..deps import current_user, forbid_on_demo, owned_clip, player_for, viewable_clip, viewable_session
from ..models import Clip, Comparison, Feedback, Job, PracticeSession, User
from ..security import check_signed, sign, sign_path
from ..storage import BLOB_PREFIX, delete_file, get_storage, is_blob_key, save_pose

router = APIRouter(tags=["clips"])

VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".avi"}
STROKE_TAGS = ("drive", "pull", "defence", "other")


class NewClip(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(gt=0)
    filename: str = Field(default="clip.mp4", max_length=255)
    stroke_tag: str | None = Field(default=None, pattern="^(drive|pull|defence|other)$")


MAX_POSE_FRAMES = 2400  # 40 s at 60 fps; a stroke clip is a few seconds


class PoseUpload(BaseModel):
    """A pose track the browser extracted with MediaPipe (browser upload mode)."""

    fps: float = Field(gt=1, le=240)
    aspect: float = Field(gt=0.2, lt=5)
    frames: list[list[list[float]]] = Field(min_length=5, max_length=MAX_POSE_FRAMES)
    model: str = Field(default="mediapipe-web", max_length=80, pattern=r"^[\w.\-/]+$")
    # longest / total seconds the video stood still (dropped frames), measured by the browser
    freeze_longest: float = Field(default=0.0, ge=0, le=600)
    freeze_total: float = Field(default=0.0, ge=0, le=600)

    def freeze(self) -> dict:
        return {"longest": round(self.freeze_longest, 2), "total": round(self.freeze_total, 2)}


class ClipUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    stroke_tag: str | None = Field(default=None, pattern="^(drive|pull|defence|other)$")
    plant_override: int | None = Field(default=None, ge=0)
    clear_plant_override: bool = False


def delete_clip_data(db: Session, clip: Clip) -> None:
    """Delete a clip with everything derived from it: files, feedback, comparisons, notes."""
    storage = get_storage()
    for key in {clip.video_key, clip.playback_key, clip.pose_key}:
        if key and not clip.synthetic:
            delete_file(storage, key)
    if clip.synthetic:
        storage.delete(clip.pose_key)
    for model in (Feedback, Comparison):
        for row in db.scalars(select(model).where(or_(model.query_clip_id == clip.id, model.match_clip_id == clip.id))):
            db.delete(row)
    for job in db.scalars(select(Job).where(Job.clip_id == clip.id)):
        db.delete(job)
    index.forget(clip.id)
    db.delete(clip)


@router.post("/sessions/{session_id}/clips")
def create_clip(session_id: str, body: NewClip, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = viewable_session(db, user, session_id)  # a coach can upload into a player's session
    forbid_on_demo(user)  # every visitor shares the demo: their videos would be visible to all
    if not get_settings().video_uploads:
        raise HTTPException(503, "Video indexing isn't available on this hosted demo: it needs FFmpeg, MediaPipe and a "
                                 "background worker. Run ShotRecall with Docker to upload your own clips.")
    limit = get_settings().max_upload_mb * 1024 * 1024
    if body.size_bytes > limit:
        raise HTTPException(413, f"Clips must be under {get_settings().max_upload_mb} MB. Trim it to the stroke.")
    suffix = PurePosixPath(body.filename).suffix.lower()
    if suffix not in VIDEO_SUFFIXES:
        raise HTTPException(415, "Upload a video file (mp4, mov, m4v, webm or avi).")

    owner = s.user_id  # the clip belongs to the batter, whoever uploads it
    existing = db.scalar(select(Clip).where(Clip.user_id == owner, Clip.content_sha256 == body.sha256))
    if existing is not None and existing.status != "pending_upload":
        return {"clip": serialize.clip(existing), "duplicate": True, "upload_url": None}

    clip = existing or Clip(user_id=owner, session_id=s.id, content_sha256=body.sha256)
    clip.title, clip.size_bytes, clip.stroke_tag = body.title.strip(), body.size_bytes, body.stroke_tag
    db.add(clip)
    db.flush()
    settings = get_settings()
    if settings.upload_mode == "browser":
        # The browser reads the poses itself and puts the video straight into Blob storage
        # through the web app, which checks this signature before handing out an upload token.
        pathname = f"videos/{owner}/{clip.id}/original{suffix}"
        clip.video_key = BLOB_PREFIX + pathname
        db.commit()
        exp, sig = sign(f"/blob/upload/{pathname}", settings.upload_url_ttl_seconds, "upload")
        return {"clip": serialize.clip(clip, s), "duplicate": False, "upload_url": None,
                "blob_upload": {"pathname": pathname, "exp": exp, "sig": sig,
                                "max_bytes": settings.max_upload_mb * 1024 * 1024}}
    clip.video_key = f"videos/{owner}/{clip.id}/original{suffix}"
    db.commit()
    url = settings.public_api_url + sign_path(f"/uploads/{clip.id}", settings.upload_url_ttl_seconds, "upload")
    return {"clip": serialize.clip(clip, s), "duplicate": False, "upload_url": url}


def _track(body: PoseUpload) -> np.ndarray:
    joints = len(JOINTS)
    if any(len(f) != joints or any(len(j) != 3 for j in f) for f in body.frames):
        raise HTTPException(422, f"Each frame needs {joints} joints of (x, y, visibility).")
    track = np.asarray(body.frames, dtype=np.float32)
    if not np.isfinite(track).all():
        raise HTTPException(422, "The pose track contains invalid numbers.")
    return track


@router.post("/clips/precheck")
def precheck(body: PoseUpload, session_id: str | None = None, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    """Run the quality gate and filming advice on a track the browser read, before any upload.

    Nothing is stored. The web app skips uploading videos that would be rejected anyway.
    """
    track = _track(body)
    batter = db.get(User, viewable_session(db, user, session_id).user_id) if session_id else user
    f = extract_features("precheck", track, body.fps, batter.handedness)
    tips, stats = capture_advice(track, body.fps, body.aspect, body.freeze())
    return {"usable": f.quality.usable, "problems": f.quality.problems, "advice": [t.to_dict() for t in tips],
            "capture": stats, "bones": [[JOINTS.index(a), JOINTS.index(b)] for a, b in BONES]}


@router.post("/clips/{clip_id}/pose")
def upload_pose(clip_id: str, body: PoseUpload, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Browser upload mode: store the browser's pose track, then index it like any other clip."""
    clip = viewable_clip(db, user, clip_id)
    if not is_blob_key(clip.video_key):
        raise HTTPException(409, "This clip is indexed on the server, not in the browser.")
    if clip.status != "pending_upload":
        raise HTTPException(409, "This clip is already indexed.")
    track = _track(body)
    clip.pose_key = f"poses/{clip.user_id}/{clip.id}.npz"
    save_pose(get_storage(), clip.pose_key, track, body.fps, body.aspect)
    clip.playback_key = clip.video_key
    clip.model_version = f"{body.model}/shotrecall-ml-{ml_version}"
    clip.quality = {"capture": {"freeze": body.freeze()}}  # the pipeline keeps it
    try:
        pipeline.index_clip(db, clip)
    except Exception as e:  # noqa: BLE001 - report, don't 500
        db.rollback()
        clip = db.get(Clip, clip_id)
        clip.status, clip.error = "failed", f"Indexing failed: {e}"
        db.commit()
    db.refresh(clip)
    return serialize.clip(clip)


@router.put("/uploads/{clip_id}")
async def upload(clip_id: str, request: Request, exp: int = Query(...), sig: str = Query(...),
                 db: Session = Depends(get_db)):
    """Signed upload target: the URL itself is the credential, so no bearer token is needed."""
    if not check_signed(f"/uploads/{clip_id}", exp, sig, "upload"):
        raise HTTPException(403, "This upload link has expired. Start the upload again.")
    clip = db.get(Clip, clip_id)
    if clip is None or clip.status != "pending_upload":
        raise HTTPException(409, "This clip is already uploaded.")

    storage = get_storage()
    path = storage.path(clip.video_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest, size, limit = hashlib.sha256(), 0, get_settings().max_upload_mb * 1024 * 1024
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "wb") as f:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                tmp.unlink(missing_ok=True)
                raise HTTPException(413, "File is larger than declared.")
            digest.update(chunk)
            f.write(chunk)
    if digest.hexdigest() != clip.content_sha256:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, "The uploaded file does not match its checksum. Try again.")
    tmp.replace(path)
    clip.size_bytes = size
    jobs.enqueue(db, clip)
    if get_settings().jobs_inline:
        jobs.run_pending(db)
    db.refresh(clip)
    return serialize.clip(clip)


@router.get("/clips")
def list_clips(status: str | None = None, player: str | None = None, user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    owner = player_for(db, user, player)
    q = (select(Clip, PracticeSession).join(PracticeSession, Clip.session_id == PracticeSession.id)
         .where(Clip.user_id == owner.id).order_by(PracticeSession.recorded_on.desc(), Clip.created_at))
    if status:
        q = q.where(Clip.status == status)
    return [serialize.clip(c, s, with_media=False) for c, s in db.execute(q).all()]


@router.get("/clips/{clip_id}")
def get_clip(clip_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return serialize.clip(viewable_clip(db, user, clip_id))


@router.get("/clips/{clip_id}/pose")
def get_pose(clip_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = viewable_clip(db, user, clip_id)
    if not c.pose_key:
        raise HTTPException(409, "This clip has not been indexed yet.")
    return serialize.pose(c)


@router.patch("/clips/{clip_id}")
def update_clip(clip_id: str, body: ClipUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = viewable_clip(db, user, clip_id)
    if body.title is not None:
        c.title = body.title.strip()
    if body.stroke_tag is not None:
        c.stroke_tag = body.stroke_tag
    if body.clear_plant_override:
        c.plant_override = None
    elif body.plant_override is not None:
        if c.n_frames is not None and body.plant_override >= c.n_frames:
            raise HTTPException(422, "That frame is past the end of the clip.")
        c.plant_override = body.plant_override
    db.commit()
    return serialize.clip(c)


@router.post("/clips/{clip_id}/retry")
def retry_clip(clip_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = viewable_clip(db, user, clip_id)
    if c.status not in ("failed", "rejected"):
        raise HTTPException(409, "Only failed or rejected clips can be re-indexed.")
    jobs.enqueue(db, c)
    if get_settings().jobs_inline:
        jobs.run_pending(db)
    db.refresh(c)
    return serialize.clip(c)


@router.delete("/clips/{clip_id}", status_code=204)
def delete_clip(clip_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    forbid_on_demo(user)
    delete_clip_data(db, owned_clip(db, user, clip_id))
    db.commit()
