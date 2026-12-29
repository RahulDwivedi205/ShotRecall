"""Turn a raw pose track into a canonical one.

Canonical frame, whatever the camera side or batting hand:
  * ``l_*`` joints are the batter's FRONT side (towards the bowler);
  * +x points towards the bowler and +y points up;
  * the origin is the mid-hip during the stance;
  * one unit is the batter's median torso length.

Raw tracks store x and y both divided by the frame height, so distances are
isotropic (x runs from 0 to the frame's aspect ratio).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .skeleton import JOINTS, J, VISIBILITY_THRESHOLD

_SWAP = np.array(
    [J[n.replace("l_", "#").replace("r_", "l_").replace("#", "r_")] for n in JOINTS]
)


@dataclass
class Canonical:
    xy: np.ndarray  # (T, J, 2) canonical coordinates, NaN where hidden
    visible: np.ndarray  # (T, J) bool
    torso: float  # torso length in raw units
    origin: np.ndarray  # (2,) raw mid-hip during stance
    flipped_x: bool
    swapped_sides: bool


def _fill_short_gaps(xy: np.ndarray, visible: np.ndarray, max_gap: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Linearly interpolate gaps of hidden frames no longer than ``max_gap``."""
    xy = xy.copy()
    visible = visible.copy()
    T = xy.shape[0]
    for j in range(xy.shape[1]):
        v = visible[:, j]
        if v.all() or not v.any():
            continue
        t = 0
        while t < T:
            if v[t]:
                t += 1
                continue
            start = t
            while t < T and not v[t]:
                t += 1
            end = t  # first visible frame after the gap, or T
            if start == 0 or end == T or end - start > max_gap:
                continue
            a, b = xy[start - 1, j], xy[end, j]
            for k in range(start, end):
                w = (k - start + 1) / (end - start + 1)
                xy[k, j] = a * (1 - w) + b * w
                visible[k, j] = True
    return xy, visible


def _smooth(xy: np.ndarray, visible: np.ndarray, radius: int = 1) -> np.ndarray:
    """Centred moving average over visible frames only (pose jitter is per-frame)."""
    if radius <= 0:
        return xy
    out = xy.copy()
    T = xy.shape[0]
    for t in range(T):
        lo, hi = max(0, t - radius), min(T, t + radius + 1)
        w = visible[lo:hi].astype(float)[..., None]  # (k, J, 1)
        s = np.nansum(np.where(w > 0, xy[lo:hi], 0.0), axis=0)
        n = w.sum(axis=0)
        avg = np.divide(s, n, out=np.full_like(s, np.nan), where=n > 0)
        out[t] = np.where(visible[t][:, None], avg, np.nan)
    return out


def canonicalize(track: np.ndarray, handedness: str = "R", stance_fraction: float = 0.15) -> Canonical:
    """Normalise a (T, J, 3) raw track into the canonical frame described above."""
    track = np.asarray(track, dtype=np.float64)
    if track.ndim != 3 or track.shape[1] != len(JOINTS) or track.shape[2] != 3:
        raise ValueError(f"expected (T, {len(JOINTS)}, 3) track, got {track.shape}")

    swapped = handedness.upper().startswith("L")
    if swapped:
        track = track[:, _SWAP]

    visible = track[:, :, 2] >= VISIBILITY_THRESHOLD
    xy = track[:, :, :2].copy()
    xy[:, :, 1] *= -1.0  # image y points down; ours points up
    xy, visible = _fill_short_gaps(xy, visible)
    xy[~visible] = np.nan
    xy = _smooth(xy, visible)

    def mid(a: str, b: str) -> np.ndarray:
        return np.nanmean(np.stack([xy[:, J[a]], xy[:, J[b]]]), axis=0)

    with np.errstate(all="ignore"), _quiet():
        hips = mid("l_hip", "r_hip")
        shoulders = mid("l_shoulder", "r_shoulder")
        torso_t = np.linalg.norm(shoulders - hips, axis=1)
        torso = float(np.nanmedian(torso_t)) if np.isfinite(torso_t).any() else float("nan")

        n_stance = max(3, int(round(xy.shape[0] * stance_fraction)))
        origin = np.nanmedian(hips[:n_stance], axis=0)
        if not np.isfinite(origin).all():
            origin = np.nanmedian(hips, axis=0)

        # Face +x: in the stance the front ankle sits nearer the bowler than the back one.
        front = np.nanmedian(xy[:n_stance, J["l_ankle"], 0])
        back = np.nanmedian(xy[:n_stance, J["r_ankle"], 0])
    flipped = bool(np.isfinite(front) and np.isfinite(back) and front < back)

    if not np.isfinite(torso) or torso <= 1e-6:
        torso = 1.0
    if not np.isfinite(origin).all():
        origin = np.zeros(2)

    out = (xy - origin) / torso
    if flipped:
        out[:, :, 0] *= -1.0
    return Canonical(out, visible, torso, origin, flipped, swapped)


class _quiet:
    """Silence numpy's all-NaN warnings inside a block."""

    def __enter__(self):
        import warnings

        self._ctx = warnings.catch_warnings()
        self._ctx.__enter__()
        warnings.simplefilter("ignore", category=RuntimeWarning)

    def __exit__(self, *exc):
        return self._ctx.__exit__(*exc)


def hip_centred(c: Canonical) -> np.ndarray:
    """Per-frame hip-centred pose (shape only, travel removed). (T, J, 2)."""
    with _quiet():
        hips = np.nanmean(np.stack([c.xy[:, J["l_hip"]], c.xy[:, J["r_hip"]]]), axis=0)
    return c.xy - hips[:, None, :]
