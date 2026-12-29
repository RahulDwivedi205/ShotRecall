"""Find the part of a clip that actually shows the batter's stroke.

Real phone clips are messier than the brief assumed. In the first real nets
footage (docs/real-clips.md) the camera swung down to the kit bags mid-clip and
MediaPipe drew a "person" on the bags; in another, shoes near the camera were
tracked for a few seconds. Both passed the visibility gate.

So: split the track wherever the tracked body jumps (no batter moves a quarter
of the frame height in one frame) or disappears for more than half a second,
throw away pieces that are much smaller than the biggest body seen (ghosts on
objects), and keep the piece with the most visible joints that also contains a
swing. Only that piece is analysed; frame numbers are reported in the full clip
so they still match the video.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .skeleton import J

VISIBLE = 0.5
JUMP = 0.25  # frame heights between consecutive detections
MAX_GAP_SECONDS = 0.5
GHOST_HEIGHT = 0.4  # pieces whose body is under 40% of the tallest piece's are not the batter
SWING_TRAVEL = 1.0  # frame heights of wrist path: below this the piece is mostly standing


@dataclass
class Segment:
    start: int
    end: int
    breaks: int  # how many times the tracking jumped or dropped out

    @property
    def trimmed(self) -> bool:
        return self.breaks > 0


def _height(track: np.ndarray, vis: np.ndarray) -> float:
    ys = np.where(vis, track[..., 1], np.nan)
    rows = vis.any(axis=1)
    if not rows.any():
        return 0.0
    return float(np.median(np.nanmax(ys[rows], axis=1) - np.nanmin(ys[rows], axis=1)))


def main_segment(track: np.ndarray, fps: float) -> Segment:
    T = len(track)
    if T == 0:
        return Segment(0, 0, 0)
    vis = track[..., 2] >= VISIBLE
    lh, rh = J["l_hip"], J["r_hip"]
    hips = vis[:, lh] & vis[:, rh]
    centre = (track[:, lh, :2] + track[:, rh, :2]) / 2
    max_gap = max(1, int(round(MAX_GAP_SECONDS * fps)))

    cuts, prev = [], None
    for t in np.flatnonzero(hips):
        if prev is not None and (t - prev > max_gap or np.linalg.norm(centre[t] - centre[prev]) > JUMP):
            cuts.append(int(t))
        prev = t
    if not cuts:
        return Segment(0, T, 0)

    bounds = [0, *cuts, T]
    pieces = list(zip(bounds, bounds[1:]))
    heights = [_height(track[s:e], vis[s:e]) for s, e in pieces]
    tallest = max(heights) or 1.0
    lw, rw = J["l_wrist"], J["r_wrist"]

    def score(i: int) -> float:
        s, e = pieces[i]
        if heights[i] < GHOST_HEIGHT * tallest:
            return 0.0
        wrists = (track[s:e, lw, :2] + track[s:e, rw, :2]) / 2
        ok = vis[s:e, lw] & vis[s:e, rw]
        travel = float(np.linalg.norm(np.diff(wrists[ok], axis=0), axis=1).sum()) if ok.sum() > 1 else 0.0
        return float(vis[s:e].sum()) * min(1.0, travel / SWING_TRAVEL)

    best = max(range(len(pieces)), key=score)
    s, e = pieces[best]
    return Segment(s, e, len(cuts))

