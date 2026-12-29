"""Per-clip features consumed by the three retrieval methods."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .analysis import Events, Quality, assess_quality, detect_events
from .normalize import Canonical, _quiet, canonicalize, hip_centred
from .segment import main_segment
from .skeleton import J, PATH_INDEX

SEQ_LEN = 48

# (joint, a, b): angle at `joint` between bones to `a` and `b`.
ANGLES = (
    ("l_knee", "l_hip", "l_ankle"),
    ("r_knee", "r_hip", "r_ankle"),
    ("l_elbow", "l_shoulder", "l_wrist"),
    ("r_elbow", "r_shoulder", "r_wrist"),
)


@dataclass
class ClipFeatures:
    clip_id: str
    mean_pose: np.ndarray  # (J*2,) method A
    path: np.ndarray  # (SEQ_LEN, P, 2) method B, NaN where hidden
    path_visible: np.ndarray  # (SEQ_LEN, P) bool
    angles: np.ndarray  # (SEQ_LEN, len(ANGLES)) radians, NaN where hidden
    active_seconds: float
    quality: Quality
    events: Events
    canonical: Canonical


def _resample(arr: np.ndarray, n: int) -> np.ndarray:
    """Linear resample along axis 0, keeping NaNs where either neighbour is NaN."""
    T = arr.shape[0]
    if T == n:
        return arr.copy()
    pos = np.linspace(0, T - 1, n)
    lo = np.floor(pos).astype(int)
    hi = np.minimum(lo + 1, T - 1)
    w = (pos - lo).reshape((-1,) + (1,) * (arr.ndim - 1))
    return arr[lo] * (1 - w) + arr[hi] * w


def _angle_series(xy: np.ndarray) -> np.ndarray:
    out = []
    for joint, a, b in ANGLES:
        v1 = xy[:, J[a]] - xy[:, J[joint]]
        v2 = xy[:, J[b]] - xy[:, J[joint]]
        cos = np.sum(v1 * v2, axis=1) / (np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1) + 1e-9)
        out.append(np.arccos(np.clip(cos, -1.0, 1.0)))
    return np.stack(out, axis=1)


def extract_features(clip_id: str, track: np.ndarray, fps: float, handedness: str = "R") -> ClipFeatures:
    # Analyse only the part that shows the batter's stroke, then report frame numbers
    # in the full clip so they still match the video.
    seg = main_segment(track, fps)
    c = canonicalize(track[seg.start:seg.end], handedness)
    q = assess_quality(c)
    ev = detect_events(c, fps)
    if seg.trimmed:
        q.segment = (seg.start, seg.end)
    window = slice(ev.active_start, ev.active_end)

    with _quiet():
        mean_pose = np.nanmean(hip_centred(c)[window], axis=0).reshape(-1)
    mean_pose = np.nan_to_num(mean_pose, nan=0.0)

    path = c.xy[window][:, PATH_INDEX]
    path = _resample(path, SEQ_LEN)
    path_visible = np.isfinite(path).all(axis=2)

    angles = _resample(_angle_series(c.xy[window]), SEQ_LEN)
    if seg.start:
        ev = replace(ev, active_start=ev.active_start + seg.start, active_end=ev.active_end + seg.start,
                     plant_frame=None if ev.plant_frame is None else ev.plant_frame + seg.start)
    return ClipFeatures(clip_id, mean_pose, path, path_visible, angles, ev.active_seconds, q, ev, c)
