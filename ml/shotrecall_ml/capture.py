"""Filming advice from a raw pose track.

The quality gate (analysis.assess_quality) decides whether a clip is usable.
This explains *how to film it better*, from the raw track before any
normalisation, so the advice can talk about the picture itself: how big the
batter is, whether they leave the frame, where the camera stands.

Input: track (T, 13, 3) of (x, y, visibility), x and y divided by frame height,
so x runs 0..aspect and y 0..1. Joints MediaPipe guesses outside the picture
keep coordinates outside those ranges.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .skeleton import J

VISIBLE = 0.5
MIN_DETECTED = 0.6  # share of frames with a batter found
MIN_HEIGHT = 0.3  # batter height / frame height
MAX_OUTSIDE = 0.15  # share of frames with head, hands or feet out of the picture
MAX_SHOULDER_RATIO = 0.55  # shoulder width / torso length: side-on views are narrow
MAX_SWITCHES = 0.02  # share of frame steps where the body jumps to someone else
MAX_SECONDS = 12.0

_GROUPS = {"head": ("nose",), "hands": ("l_wrist", "r_wrist"), "feet": ("l_ankle", "r_ankle")}


@dataclass
class Advice:
    code: str
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def _median(x: np.ndarray) -> float | None:
    x = x[np.isfinite(x)]
    return float(np.median(x)) if len(x) else None


def capture_stats(track: np.ndarray, fps: float, aspect: float) -> dict:
    T = len(track)
    vis = track[..., 2] >= VISIBLE
    detected = vis.sum(axis=1) >= 6
    stats: dict = {"seconds": round(T / fps, 2) if fps else None, "aspect": round(aspect, 3),
                   "detected": round(float(detected.mean()), 3) if T else 0.0}
    if not detected.any():
        return stats
    d, dv = track[detected], vis[detected]

    ys = np.where(dv, d[..., 1], np.nan)
    with np.errstate(all="ignore"):
        stats["height"] = _median(np.nanmax(ys, axis=1) - np.nanmin(ys, axis=1))

    outside = {}
    for group, names in _GROUPS.items():
        idx = [J[n] for n in names]
        x, y = d[:, idx, 0], d[:, idx, 1]
        out = (x < 0) | (x > aspect) | (y < 0) | (y > 1)
        outside[group] = round(float(out.any(axis=1).mean()), 3)
    stats["outside"] = outside

    ls, rs, lh, rh = (J[n] for n in ("l_shoulder", "r_shoulder", "l_hip", "r_hip"))
    ok = dv[:, ls] & dv[:, rs] & dv[:, lh] & dv[:, rh]
    if ok.sum() >= 5:
        s = d[ok]
        width = np.abs(s[:, ls, 0] - s[:, rs, 0])
        torso = np.linalg.norm((s[:, ls, :2] + s[:, rs, :2]) / 2 - (s[:, lh, :2] + s[:, rh, :2]) / 2, axis=1)
        stats["shoulder_ratio"] = _median(width / np.maximum(torso, 1e-6))

    hips_ok = vis[:, lh] & vis[:, rh]
    if hips_ok.sum() >= 5:
        centre = (track[hips_ok][:, lh, :2] + track[hips_ok][:, rh, :2]) / 2
        steps = np.linalg.norm(np.diff(centre, axis=0), axis=1)
        stats["switches"] = round(float((steps > 0.25).mean()), 3)
    return stats


def capture_advice(track: np.ndarray, fps: float, aspect: float) -> tuple[list[Advice], dict]:
    """Concrete filming tips, most important first, plus the numbers behind them."""
    s = capture_stats(track, fps, aspect)
    tips: list[Advice] = []
    if s["detected"] < MIN_DETECTED:
        tips.append(Advice("no_batter", f"A batter was found in only {s['detected']:.0%} of frames. Keep the batter clearly "
                                        "visible, well lit and the biggest person in the picture."))
    if s.get("switches", 0) > MAX_SWITCHES:
        tips.append(Advice("other_people", "The tracking keeps jumping to someone else (bowler, keeper, umpire or the next "
                                           "net). Frame the shot so the batter is the biggest person in it."))
    if s.get("height") is not None and s["height"] < MIN_HEIGHT:
        tips.append(Advice("too_small", f"The batter fills only {s['height']:.0%} of the frame height. Move closer "
                                        "(about 5 to 8 m) so they fill about half of it."))
    out = [g for g, f in s.get("outside", {}).items() if f > MAX_OUTSIDE]
    if out:
        worst = max(s["outside"][g] for g in out)
        tips.append(Advice("cut_off", f"The batter's {' and '.join(out)} leave the picture in {worst:.0%} of frames. "
                                      "Step back or re-aim so head, feet and the top of the backlift stay in."))
    if s.get("shoulder_ratio") is not None and s["shoulder_ratio"] > MAX_SHOULDER_RATIO:
        tips.append(Advice("not_side_on", "The camera seems to face the batter from the front or from behind. Film "
                                          "side-on: level with the batting crease, at right angles to the pitch."))
    if aspect < 1:
        tips.append(Advice("portrait", "Turn the phone sideways. Landscape fits the whole stride and swing."))
    if s["seconds"] and s["seconds"] > MAX_SECONDS:
        tips.append(Advice("too_long", f"This clip is {s['seconds']:.0f} s long. Trim it to one stroke (2 to 6 s)."))
    return tips, s
