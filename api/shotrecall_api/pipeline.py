"""Index one clip: transcode, extract poses, gate quality, detect events."""

from __future__ import annotations

from shotrecall_ml import __version__ as ml_version
from shotrecall_ml.capture import capture_advice
from shotrecall_ml.features import extract_features
from sqlalchemy.orm import Session

from . import index, pose
from .config import get_settings
from .models import Clip, User
from .storage import get_storage, is_blob_key, load_pose, save_pose


def index_clip(db: Session, clip: Clip) -> None:
    storage = get_storage()
    settings = get_settings()
    user = db.get(User, clip.user_id)
    freeze = ((clip.quality or {}).get("capture") or {}).get("freeze")  # kept across re-indexing

    if clip.synthetic:
        # Seeded synthetic clips arrive with a pose track and no video.
        track, fps, aspect = load_pose(storage, clip.pose_key)
        version = f"synthetic/shotrecall-ml-{ml_version}"
    elif is_blob_key(clip.video_key):
        # Browser upload mode: the browser ran MediaPipe and sent the track.
        track, fps, aspect = load_pose(storage, clip.pose_key)
        version = clip.model_version or f"browser/shotrecall-ml-{ml_version}"
    else:
        src = storage.path(clip.video_key)
        playback_key = f"videos/{clip.user_id}/{clip.id}/playback.mp4"
        if pose.transcode(src, storage.path(playback_key)):
            clip.playback_key = playback_key
            video = storage.path(playback_key)
        else:
            clip.playback_key = clip.video_key
            video = src
        track, fps, aspect, freeze = pose.extract(video, pose.ensure_model(settings.model_cache_dir))
        clip.pose_key = f"poses/{clip.user_id}/{clip.id}.npz"
        save_pose(storage, clip.pose_key, track, fps, aspect)
        version = f"{pose.model_version()}/shotrecall-ml-{ml_version}"

    f = extract_features(clip.id, track, fps, user.handedness if user else "R")
    clip.fps, clip.n_frames, clip.aspect = fps, int(track.shape[0]), aspect
    tips, stats = capture_advice(track, fps, aspect, freeze)
    clip.quality = {**f.quality.to_dict(), "advice": [t.to_dict() for t in tips], "capture": stats}
    clip.events = f.events.to_dict()
    clip.model_version = version
    clip.status = "ready" if f.quality.usable else "rejected"
    clip.error = None if f.quality.usable else " ".join(f.quality.problems)
    index.forget(clip.id)
    db.commit()
