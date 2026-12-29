"""Per-clip analysis: pose quality gate, active window and foot-plant event."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

from .normalize import Canonical, _quiet
from .skeleton import CRITICAL_JOINTS, J

MIN_FRAMES = 20
MIN_CRITICAL_VISIBLE = 0.6
MIN_WRIST_TRAVEL = 1.2  # torso lengths of wrist path inside the clip


@dataclass
class Quality:
    usable: bool
    frames: int
    visibility: dict[str, float]  # fraction of frames each critical joint is visible
    wrist_travel: float
    problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Events:
    plant_frame: int | None  # frame where the striding foot lands
    plant_side: str | None  # "front" or "back"
    active_start: int
    active_end: int  # exclusive
    fps: float

    @property
    def active_seconds(self) -> float:
        return (self.active_end - self.active_start) / self.fps

    def to_dict(self) -> dict:
        d = asdict(self)
        d["active_seconds"] = round(self.active_seconds, 3)
        return d


def _speed(path: np.ndarray, fps: float) -> np.ndarray:
    """Frame-to-frame speed of a (T, 2) path in units/second, NaN-safe, length T."""
    v = np.linalg.norm(np.diff(path, axis=0), axis=1) * fps
    v = np.concatenate([v[:1], v]) if len(v) else np.zeros(len(path))
    return np.nan_to_num(v, nan=0.0)


def wrist_path(c: Canonical) -> np.ndarray:
    with _quiet():
        return np.nanmean(np.stack([c.xy[:, J["l_wrist"]], c.xy[:, J["r_wrist"]]]), axis=0)


def assess_quality(c: Canonical) -> Quality:
    T = c.xy.shape[0]
    vis = {name: float(c.visible[:, J[name]].mean()) if T else 0.0 for name in CRITICAL_JOINTS}
    wp = wrist_path(c)
    steps = np.linalg.norm(np.diff(wp, axis=0), axis=1)
    travel = float(np.nansum(steps)) if len(steps) else 0.0

    problems: list[str] = []
    if T < MIN_FRAMES:
        problems.append(f"Clip is too short ({T} frames); trim to the whole stroke.")
    hidden = [n for n, f in vis.items() if f < MIN_CRITICAL_VISIBLE]
    if hidden:
        worst = min(hidden, key=lambda n: vis[n])
        pretty = ", ".join(n.replace("l_", "front ").replace("r_", "back ") for n in hidden)
        problems.append(
            f"{pretty} hidden in {round((1 - vis[worst]) * 100)}% of frames. "
            "Film side-on with the whole batter in frame."
        )
    if travel < MIN_WRIST_TRAVEL and not hidden:
        problems.append("Too little usable motion: the hands barely move in this clip.")
    return Quality(not problems, T, {k: round(v, 3) for k, v in vis.items()}, round(travel, 3), problems)


def detect_events(c: Canonical, fps: float) -> Events:
    T = c.xy.shape[0]
    wp = wrist_path(c)
    ws = _speed(wp, fps)
    if T == 0 or ws.max() <= 0:
        return Events(None, None, 0, T, fps)

    # Active window: where the hands move faster than 12% of their peak, plus a margin.
    active = np.where(ws > 0.12 * ws.max())[0]
    margin = int(round(0.1 * fps))
    a0 = max(0, int(active[0]) - margin)
    a1 = min(T, int(active[-1]) + 1 + margin)

    # Foot plant: the ankle that travels furthest is the striding foot; it lands
    # when its speed falls below 40% of its peak (tuned: median error 1 frame).
    best = None
    for side, name in (("front", "l_ankle"), ("back", "r_ankle")):
        path = c.xy[:, J[name]]
        if np.isfinite(path).sum() < 0.5 * path.size:
            continue
        with _quiet():
            travel = float(np.nanmax(path[:, 0]) - np.nanmin(path[:, 0]))
        if best is None or travel > best[1]:
            best = (side, travel, path)

    plant = None
    side = None
    if best is not None and best[1] > 0.15:
        side, _, path = best
        s = _speed(path, fps)
        peak = int(np.argmax(s))
        after = np.where(s[peak:] < 0.4 * s[peak])[0]
        if len(after):
            plant = peak + int(after[0])
    return Events(plant, side, a0, a1, fps)
