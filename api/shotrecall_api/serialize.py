"""JSON shapes returned by the API."""

from __future__ import annotations

from shotrecall_ml.skeleton import BONES, JOINTS

from .config import get_settings
from .models import Clip, Comparison, Note, PracticeSession, User
from .security import sign_path
from .storage import get_storage, is_blob_key, load_pose


def user(u: User) -> dict:
    s = get_settings()
    return {"id": u.id, "email": u.email, "name": u.name, "handedness": u.handedness, "role": u.role or "player",
            "demo": u.email in (s.demo_email, s.demo_coach_email)}


def media_url(key: str | None) -> str | None:
    if is_blob_key(key):
        # The web app checks the signature and redirects to a short-lived Blob URL.
        s = get_settings()
        return s.web_origins[0] + sign_path(f"/media/{key}", s.media_url_ttl_seconds)
    return _api_media_url(key)


def _api_media_url(key: str | None) -> str | None:
    if not key:
        return None
    s = get_settings()
    return s.public_api_url + sign_path(f"/media/{key}", s.media_url_ttl_seconds)


def clip(c: Clip, session: PracticeSession | None = None, with_media: bool = True) -> dict:
    s = session or c.session
    ev = c.events or {}
    return {
        "id": c.id,
        "owner_id": c.user_id,
        "title": c.title,
        "status": c.status,
        "session": {"id": s.id, "label": s.label, "recorded_on": s.recorded_on} if s else None,
        "stroke_tag": c.stroke_tag,
        "fps": c.fps,
        "n_frames": c.n_frames,
        "aspect": c.aspect,
        "quality": c.quality,
        "events": {**ev, "plant_frame": c.plant_frame, "plant_detected": ev.get("plant_frame"),
                   "plant_corrected": c.plant_override is not None},
        "error": c.error,
        "synthetic": c.synthetic,
        "model_version": c.model_version,
        "video_url": media_url(c.playback_key) if with_media else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


def pose(c: Clip) -> dict:
    track, fps, aspect = load_pose(get_storage(), c.pose_key)
    return {
        "fps": fps,
        "aspect": aspect,
        "joints": list(JOINTS),
        "bones": [[JOINTS.index(a), JOINTS.index(b)] for a, b in BONES],
        "frames": [[[round(float(v), 4) for v in j] for j in f] for f in track],
    }


def session(s: PracticeSession) -> dict:
    counts: dict[str, int] = {}
    for c in s.clips:
        counts[c.status] = counts.get(c.status, 0) + 1
    return {"id": s.id, "label": s.label, "recorded_on": s.recorded_on, "camera_label": s.camera_label,
            "clip_count": len(s.clips), "status_counts": counts}


def note(n: Note, viewer_id: str | None = None) -> dict:
    return {"id": n.id, "clip_id": n.clip_id, "frame": n.frame, "body": n.body,
            "author": n.author.name if n.author else None, "author_id": n.user_id,
            "mine": viewer_id is not None and n.user_id == viewer_id,
            "created_at": n.created_at.isoformat() if n.created_at else None}


def comparison(cmp: Comparison, query: Clip, match: Clip, alignment: list, show_video: bool = True,
               viewer_id: str | None = None) -> dict:
    return {
        "id": cmp.id,
        "method": cmp.method,
        "sync_offset": cmp.sync_offset,
        "query": clip(query, with_media=show_video),
        "match": clip(match, with_media=show_video),
        "alignment": alignment,
        "notes": [note(n, viewer_id) for n in cmp.notes],
        "owner_id": cmp.user_id,
        "is_owner": viewer_id is not None and viewer_id == cmp.user_id,
    }
