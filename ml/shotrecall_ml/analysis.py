"""Per-clip analysis: pose quality gate, active window and foot-plant event."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

from .normalize import Canonical, _quiet
from .skeleton import CRITICAL_JOINTS, J

MIN_FRAMES = 20
MIN_CRITICAL_VISIBLE = 0.6
# Wrists: in real side-on footage one wrist hides behind the bat, the other hand or the
# body for long stretches (the front arm in a pull's follow-through). The hands grip the
# same handle, so one clearly visible wrist plus the other some of the time is enough.
MIN_BEST_WRIST = 0.6
MIN_OTHER_WRIST = 0.4
MIN_WRIST_TRAVEL = 1.2  # torso lengths of wrist path inside the clip
MIN_STRIDE = 0.15  # torso lengths; below this no foot plant is reported
PLANT_SPEED_FRACTION = 0.6  # tuned on synthetic clips: median error 0 frames
# Real clips (docs/real-clips.md) carry bat-tapping before the stroke and a walk-off after
# it. The stroke is looked for in the STROKE_SECONDS stretch with the most hand movement,
# and the foot plant no later than PLANT_AFTER_PEAK after the fastest hand speed in it:
# in every synthetic clip the plant lands 1.0 s before to 0.1 s after that peak, while
# on the real clips the old whole-clip rule picked the recovery step after the shot.
STROKE_SECONDS = 3.0
PLANT_AFTER_PEAK = 0.1


@dataclass
class Quality:
    usable: bool
    frames: int
    visibility: dict[str, float]  # fraction of frames each critical joint is visible
    wrist_travel: float
    problems: list[str] = field(default_factory=list)
    segment: tuple[int, int] | None = None  # frames used, when the clip was trimmed (see segment.py)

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


def _smooth1d(x: np.ndarray, radius: int = 2) -> np.ndarray:
    """Moving average; landmark jitter makes raw joint speeds spiky."""
    if radius <= 0 or len(x) < 2 * radius + 1:
        return x
    k = np.ones(2 * radius + 1) / (2 * radius + 1)
    return np.convolve(np.pad(x, radius, mode="edge"), k, mode="valid")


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
    wrists = sorted(("l_wrist", "r_wrist"), key=lambda n: vis[n])
    hidden = [n for n, f in vis.items() if "wrist" not in n and f < MIN_CRITICAL_VISIBLE]
    if vis[wrists[1]] < MIN_BEST_WRIST:
        hidden = wrists + hidden
    elif vis[wrists[0]] < MIN_OTHER_WRIST:
        hidden = [wrists[0], *hidden]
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

    # The stroke: the STROKE_SECONDS stretch with the most hand movement (the whole clip
    # when it is shorter), then where the hands move faster than 12% of their peak in
    # it, plus a margin.
    span = min(T, int(round(STROKE_SECONDS * fps)))
    moved = np.concatenate([[0.0], np.cumsum(ws)])
    s0 = int(np.argmax(moved[span:] - moved[: T - span + 1]))
    stroke = ws[s0 : s0 + span]
    peak = s0 + int(np.argmax(stroke))
    active = s0 + np.where(stroke > 0.12 * stroke.max())[0]
    margin = int(round(0.1 * fps))
    a0 = max(0, int(active[0]) - margin)
    a1 = min(T, int(active[-1]) + 1 + margin)

    # Foot plant. The striding foot is the ankle with the largest net displacement
    # in its natural direction (front foot towards the bowler, back foot away)
    # between the start of the stroke and just after the hands' peak speed.
    # It lands when its speed, from a smoothed position, falls below
    # PLANT_SPEED_FRACTION of its peak. Smoothing matters: raw landmark jitter
    # produces speed spikes larger than a short stride.
    lo, hi = s0, min(s0 + span, peak + 1 + int(round(PLANT_AFTER_PEAK * fps)))
    L = hi - lo
    n = max(3, int(round(0.15 * L)))
    best = None
    for side, name, direction in (("front", "l_ankle", 1.0), ("back", "r_ankle", -1.0)):
        x = c.xy[lo:hi, J[name], 0]
        ok = np.isfinite(x)
        if ok.sum() < 0.5 * L:
            continue
        x = _smooth1d(np.interp(np.arange(L), np.where(ok)[0], x[ok]), radius=2)
        stride = direction * (float(np.median(x[-n:])) - float(np.median(x[:n])))
        if best is None or stride > best[1]:
            best = (side, stride, x)

    plant = None
    side = None
    if best is not None and best[1] > MIN_STRIDE:
        side, _, x = best
        foot = np.abs(np.gradient(x)) * fps
        fastest = int(np.argmax(foot))
        after = np.where(foot[fastest:] < PLANT_SPEED_FRACTION * foot[fastest])[0]
        if len(after):
            plant = lo + fastest + int(after[0])
    return Events(plant, side, a0, a1, fps)
