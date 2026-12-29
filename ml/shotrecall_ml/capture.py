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

from .segment import main_segment
from .skeleton import J

# Thresholds checked against the first real nets clips (docs/real-clips.md): seven
# portrait phone clips of one batter, filmed through netting and sent over WhatsApp.
VISIBLE = 0.5
MIN_DETECTED = 0.6  # share of frames with a batter found
MIN_HEIGHT = 0.15  # nose-to-ankle / frame height. Real usable clips measured 0.19 to 0.34
MAX_OUTSIDE = 0.15  # share of frames with head, hands or feet out of the picture
MAX_SECONDS = 12.0
MAX_FREEZE = 0.25  # seconds the picture stands still (dropped frames)
MAX_FREEZE_TOTAL = 0.5
# Dropped after the real clips: a "not side-on" check from shoulder width. Real side-on
# clips measured 0.4 to 0.6, the same as footage from behind the bowler. And a
# "film landscape" tip: every real clip was portrait, and portrait worked fine.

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
    seg = main_segment(track, fps)
    T = len(track)
    stats_extra = {"breaks": seg.breaks, "segment": [seg.start, seg.end]}
    track = track[seg.start:seg.end]
    vis = track[..., 2] >= VISIBLE
    detected = vis.sum(axis=1) >= 6
    stats: dict = {"seconds": round(T / fps, 2) if fps else None, "aspect": round(aspect, 3),
                   "detected": round(float(detected.mean()), 3) if len(track) else 0.0, **stats_extra}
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

    return stats


def capture_advice(track: np.ndarray, fps: float, aspect: float,
                   freeze: dict | None = None) -> tuple[list[Advice], dict]:
    """Concrete filming tips, most important first, plus the numbers behind them.

    `freeze`: {"longest", "total"} seconds the picture stood still, measured from frame
    timestamps (server) or identical frames (browser); the pose track can't show it.
    """
    s = capture_stats(track, fps, aspect)
    tips: list[Advice] = []
    if freeze:
        s["freeze"] = freeze
        if freeze.get("longest", 0) >= MAX_FREEZE or freeze.get("total", 0) >= MAX_FREEZE_TOTAL:
            tips.append(Advice("frozen", f"The video freezes for up to {freeze['longest']:.1f} s "
                                         f"({freeze['total']:.1f} s in all): frames were dropped, which distorts the "
                                         "swing's timing. WhatsApp often does this. Send the clip as a document, or "
                                         "upload it straight from the phone."))
    if s["detected"] < MIN_DETECTED:
        tips.append(Advice("no_batter", f"A batter was found in only {s['detected']:.0%} of frames. Keep the batter clearly "
                                        "visible, well lit and the biggest person in the picture."))
    if s["breaks"]:
        a, b = s["segment"]
        tips.append(Advice("tracking_jumped", f"The camera moved or the tracking jumped to something else (kit bags, "
                                              f"people in the next net) during the clip, so only {(b - a) / fps:.1f} s of "
                                              "it was used. Keep the phone still on the batter, with no bags or people "
                                              "close to the lens."))
    if s.get("height") is not None and s["height"] < MIN_HEIGHT:
        tips.append(Advice("too_small", f"The batter fills only {s['height']:.0%} of the frame height. Move closer "
                                        "(about 5 to 8 m) so they fill about half of it."))
    out = [g for g, f in s.get("outside", {}).items() if f > MAX_OUTSIDE]
    if out:
        worst = max(s["outside"][g] for g in out)
        tips.append(Advice("cut_off", f"The batter's {' and '.join(out)} leave the picture in {worst:.0%} of frames. "
                                      "Step back or re-aim so head, feet and the top of the backlift stay in"
                                      + (", or turn the phone sideways." if aspect < 1 else ".")))
    if s["seconds"] and s["seconds"] > MAX_SECONDS:
        tips.append(Advice("too_long", f"This clip is {s['seconds']:.0f} s long. Trim it to one stroke (2 to 6 s)."))
    return tips, s
