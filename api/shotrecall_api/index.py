"""In-process feature cache and search over a user's indexed clips."""

from __future__ import annotations

import threading
from functools import lru_cache

import numpy as np
from shotrecall_ml.dtw import dtw_path
from shotrecall_ml.features import SEQ_LEN, ClipFeatures, extract_features
from shotrecall_ml.methods.ranker import Ranker
from shotrecall_ml.search import Library, Result

from .config import get_settings
from .models import Clip
from .storage import get_storage, load_pose

_lock = threading.Lock()
_cache: dict[tuple[str, str, str], ClipFeatures] = {}


def features_for(clip: Clip, handedness: str) -> ClipFeatures:
    key = (clip.id, clip.model_version or "", handedness)
    with _lock:
        if key in _cache:
            return _cache[key]
    track, fps, _ = load_pose(get_storage(), clip.pose_key)
    f = extract_features(clip.id, track, fps, handedness)
    with _lock:
        _cache[key] = f
    return f


def forget(clip_id: str) -> None:
    with _lock:
        for k in [k for k in _cache if k[0] == clip_id]:
            del _cache[k]


@lru_cache
def ranker() -> Ranker | None:
    path = get_settings().ranker_path
    try:
        return Ranker.load(path)
    except (OSError, ValueError):
        return None


def available_methods() -> list[dict]:
    r = ranker()
    out = [
        {"id": "A", "label": "Mean pose", "detail": "Cosine distance between average hip-centred poses"},
        {"id": "B", "label": "Joint paths", "detail": "DTW over wrist, knee, ankle and shoulder paths", "default": True},
    ]
    if r is not None:
        out.append({"id": "C", "label": "Trained ranker", "detail": "Logistic regression on pair features",
                    "retained": bool(r.meta.get("retained")), "reason": r.meta.get("reason")})
    return out


def search(query: Clip, candidates: list[Clip], handedness: str, method: str, k: int) -> list[Result]:
    lib = Library(ranker=ranker())
    for c in candidates:
        lib.add(features_for(c, handedness))
    return lib.search(features_for(query, handedness), method, k=k)


def alignment(query: Clip, match: Clip, handedness: str) -> list[list[int]]:
    """Frame-to-frame DTW alignment inside the two active windows, as [query_frame, match_frame] pairs."""
    q, m = features_for(query, handedness), features_for(match, handedness)
    _, path = dtw_path(q.path, q.path_visible, m.path, m.path_visible)

    def to_frame(i: int, f: ClipFeatures) -> int:
        a0, a1 = f.events.active_start, f.events.active_end
        return int(round(a0 + i * (a1 - 1 - a0) / (SEQ_LEN - 1)))

    pairs: dict[int, list[int]] = {}
    for i, j in path:
        pairs.setdefault(to_frame(i, q), []).append(to_frame(j, m))
    return [[qf, int(np.median(ms))] for qf, ms in sorted(pairs.items())]
