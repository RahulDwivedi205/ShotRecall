"""Synthetic side-on batting pose tracks.

SYNTHETIC DATA. These are hand-authored keyframe skeletons with noise, not
recordings of real players. They let the pipeline, the UI and the evaluation
run end to end before the pilot footage exists, and they reproduce the dataset
shape from the brief: 5 players x 3 sessions x (4 drives, 4 pulls, 4 defensive
shots) = 180 clips, with mishits, tempo changes, hidden joints, left-handers,
both camera sides and a few clips that should fail the quality gate.

Keyframes are authored in the canonical frame (see normalize.py): torso units,
y up, +x towards the bowler, ``l_*`` = front side.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from .skeleton import JOINTS, J

FPS = 30.0
ASPECT = 16 / 9
STROKES = ("drive", "pull", "defence")
COACH_STRIDE_TOLERANCE = 0.15  # torso lengths

Pose = dict[str, tuple[float, float]]

STANCE: Pose = {
    "nose": (0.25, 1.32),
    "l_shoulder": (0.12, 0.98), "r_shoulder": (-0.02, 0.98),
    "l_elbow": (0.10, 0.45), "r_elbow": (-0.08, 0.52),
    "l_wrist": (-0.10, 0.18), "r_wrist": (-0.08, 0.24),
    "l_hip": (0.07, 0.0), "r_hip": (-0.07, 0.0),
    "l_knee": (0.30, -0.82), "r_knee": (-0.22, -0.82),
    "l_ankle": (0.38, -1.70), "r_ankle": (-0.38, -1.70),
}


def _p(base: Pose, **kw: tuple[float, float]) -> Pose:
    out = dict(base)
    out.update(kw)
    return out


# --- keyframes: (phase in 0..1, pose) -------------------------------------------------
DRIVE_STRIDE = 0.85
DRIVE = [
    (0.00, STANCE),
    (0.30, _p(STANCE, l_wrist=(-0.50, 1.05), r_wrist=(-0.45, 1.12), l_elbow=(-0.12, 0.80), r_elbow=(-0.28, 0.72),
              l_ankle=(0.50, -1.58), l_knee=(0.40, -0.78))),
    (0.50, _p(STANCE, nose=(0.75, 1.18), l_shoulder=(0.55, 0.90), r_shoulder=(0.40, 0.90),
              l_elbow=(0.30, 0.72), r_elbow=(0.15, 0.66), l_wrist=(-0.05, 0.95), r_wrist=(0.0, 1.00),
              l_hip=(0.42, -0.08), r_hip=(0.28, -0.08), l_knee=(0.95, -0.80), r_knee=(0.05, -0.90),
              l_ankle=(1.23, -1.70))),
    (0.62, _p(STANCE, nose=(0.95, 1.10), l_shoulder=(0.70, 0.85), r_shoulder=(0.55, 0.85),
              l_elbow=(0.85, 0.40), r_elbow=(0.70, 0.45), l_wrist=(0.95, -0.05), r_wrist=(0.90, 0.02),
              l_hip=(0.50, -0.12), r_hip=(0.36, -0.12), l_knee=(1.00, -0.85), r_knee=(0.10, -0.95),
              l_ankle=(1.23, -1.70))),
    (0.85, _p(STANCE, nose=(0.95, 1.15), l_shoulder=(0.70, 0.90), r_shoulder=(0.60, 0.90),
              l_elbow=(1.00, 1.05), r_elbow=(0.85, 1.10), l_wrist=(0.95, 1.45), r_wrist=(0.90, 1.50),
              l_hip=(0.50, -0.12), r_hip=(0.36, -0.12), l_knee=(1.00, -0.85), r_knee=(0.12, -0.90),
              l_ankle=(1.23, -1.70), r_ankle=(-0.30, -1.60))),
    (1.00, None),
]

PULL_STRIDE = 0.45  # how far the back foot goes back and across
PULL = [
    (0.00, STANCE),
    (0.30, _p(STANCE, l_wrist=(-0.50, 1.10), r_wrist=(-0.45, 1.18), l_elbow=(-0.12, 0.82), r_elbow=(-0.28, 0.75))),
    (0.48, _p(STANCE, nose=(0.05, 1.40), l_shoulder=(-0.02, 1.02), r_shoulder=(-0.20, 1.02),
              l_elbow=(-0.10, 0.92), r_elbow=(-0.30, 0.85), l_wrist=(-0.45, 1.20), r_wrist=(-0.40, 1.25),
              l_hip=(-0.10, 0.02), r_hip=(-0.24, 0.02), l_knee=(0.18, -0.80), r_knee=(-0.45, -0.82),
              l_ankle=(0.32, -1.68), r_ankle=(-0.83, -1.70))),
    (0.62, _p(STANCE, nose=(0.10, 1.38), l_shoulder=(0.05, 1.00), r_shoulder=(-0.25, 1.00),
              l_elbow=(0.30, 0.80), r_elbow=(0.15, 0.78), l_wrist=(0.55, 0.80), r_wrist=(0.50, 0.88),
              l_hip=(-0.08, 0.02), r_hip=(-0.22, 0.02), l_knee=(0.18, -0.80), r_knee=(-0.45, -0.82),
              l_ankle=(0.32, -1.68), r_ankle=(-0.83, -1.70))),
    (0.85, _p(STANCE, nose=(0.02, 1.38), l_shoulder=(-0.15, 1.00), r_shoulder=(0.00, 1.00),
              l_elbow=(-0.15, 1.05), r_elbow=(-0.30, 1.00), l_wrist=(-0.55, 0.95), r_wrist=(-0.50, 1.02),
              l_hip=(-0.08, 0.02), r_hip=(-0.22, 0.02), l_knee=(0.10, -0.75), r_knee=(-0.45, -0.82),
              l_ankle=(0.15, -1.55), r_ankle=(-0.83, -1.70))),
    (1.00, None),
]

DEFENCE_STRIDE = 0.60
DEFENCE = [
    (0.00, STANCE),
    (0.30, _p(STANCE, l_wrist=(-0.32, 0.75), r_wrist=(-0.28, 0.82), l_elbow=(-0.05, 0.65), r_elbow=(-0.18, 0.62))),
    (0.52, _p(STANCE, nose=(0.72, 1.18), l_shoulder=(0.48, 0.90), r_shoulder=(0.34, 0.90),
              l_elbow=(0.40, 0.60), r_elbow=(0.25, 0.55), l_wrist=(0.20, 0.55), r_wrist=(0.22, 0.62),
              l_hip=(0.30, -0.08), r_hip=(0.16, -0.08), l_knee=(0.80, -0.80), r_knee=(-0.02, -0.92),
              l_ankle=(0.98, -1.70))),
    (0.64, _p(STANCE, nose=(0.80, 1.12), l_shoulder=(0.52, 0.88), r_shoulder=(0.38, 0.88),
              l_elbow=(0.62, 0.55), r_elbow=(0.48, 0.50), l_wrist=(0.70, 0.15), r_wrist=(0.68, 0.22),
              l_hip=(0.32, -0.10), r_hip=(0.18, -0.10), l_knee=(0.82, -0.82), r_knee=(-0.02, -0.92),
              l_ankle=(0.98, -1.70))),
    (1.00, None),
]

KEYFRAMES = {"drive": DRIVE, "pull": PULL, "defence": DEFENCE}
DEFAULT_STRIDE = {"drive": DRIVE_STRIDE, "pull": PULL_STRIDE, "defence": DEFENCE_STRIDE}
STRIDE_FOOT = {"drive": "l_ankle", "pull": "r_ankle", "defence": "l_ankle"}
STRIDE_SIGN = {"drive": 1.0, "pull": -1.0, "defence": 1.0}

# How much each joint follows a longer or shorter stride (front-foot strokes).
FOLLOW = {"l_ankle": 1.0, "l_knee": 0.8, "r_knee": 0.2, "r_ankle": 0.0, "l_hip": 0.45, "r_hip": 0.45}
FOLLOW_PULL = {"r_ankle": 1.0, "r_knee": 0.7, "l_hip": 0.4, "r_hip": 0.4}


@dataclass
class ClipMeta:
    clip_id: str
    player_id: str
    session_id: str
    session_index: int
    recorded_on: str
    stroke: str
    mishit: bool
    stride: float  # torso lengths the striding foot travels
    tempo: float  # stroke duration multiplier
    handedness: str
    camera_side: str
    fps: float
    n_frames: int
    plant_frame: int  # ground-truth frame where the striding foot lands
    failure: str | None  # expected quality-gate failure, if any
    synthetic: bool = True


@dataclass
class Player:
    player_id: str
    handedness: str
    stride: dict[str, float]
    backlift: float
    tempo: float
    height: float  # torso length as a fraction of frame height


def coach_useful(a: ClipMeta, b: ClipMeta) -> bool:
    """Proxy coach label: same stroke family, similar footwork, like-for-like outcome.

    A mishit is most useful next to other mishits (the repeated-dismissal pattern).
    Stands in for a real coach's judgement on synthetic data only; never fed to a model
    as an input (it is a training target for method C and an evaluation label).
    """
    return (a.stroke == b.stroke and a.mishit == b.mishit
            and abs(a.stride - b.stride) <= COACH_STRIDE_TOLERANCE)


def _keyframe_pose(stroke: str, idx: int, stride: float, backlift: float, mishit: bool) -> Pose:
    frames = KEYFRAMES[stroke]
    pose = frames[idx][1] or frames[idx - 1][1]
    pose = dict(pose)
    t = frames[idx][0]
    default = DEFAULT_STRIDE[stroke]
    delta = stride - default

    if t >= 0.45:  # from the foot plant onwards the stride length shifts the body
        follow = FOLLOW_PULL if stroke == "pull" else FOLLOW
        upper = 0.35 if stroke == "pull" else 0.45
        legs = ("l_ankle", "r_ankle", "l_knee", "r_knee")
        for name in JOINTS:
            f = follow.get(name, 0.0 if name in legs else upper)
            x, y = pose[name]
            pose[name] = (x + STRIDE_SIGN[stroke] * f * delta, y)
    if 0.2 <= t <= 0.5:
        for w in ("l_wrist", "r_wrist", "l_elbow", "r_elbow"):
            x, y = pose[w]
            pose[w] = (x, y + backlift * (1.0 if "wrist" in w else 0.6))

    if mishit and t >= 0.6:
        if stroke == "drive":  # chased it: follow-through cut short, head falls away
            if t >= 0.85:
                pose["l_wrist"], pose["r_wrist"] = (0.85, 0.55), (0.80, 0.62)
                pose["l_elbow"], pose["r_elbow"] = (0.75, 0.55), (0.62, 0.55)
            pose["nose"] = (pose["nose"][0] - 0.30, pose["nose"][1] + 0.05)
        elif stroke == "pull":  # top edge: bat comes through too low, little wrap
            if t < 0.85:
                pose["l_wrist"], pose["r_wrist"] = (0.55, 0.35), (0.50, 0.42)
            else:
                pose["l_wrist"], pose["r_wrist"] = (0.10, 0.90), (0.12, 0.98)
        else:  # defence: hands pushed away from the body
            pose["l_wrist"] = (pose["l_wrist"][0] + 0.35, pose["l_wrist"][1] + 0.12)
            pose["r_wrist"] = (pose["r_wrist"][0] + 0.35, pose["r_wrist"][1] + 0.12)
            pose["l_elbow"] = (pose["l_elbow"][0] + 0.20, pose["l_elbow"][1] + 0.05)
    return pose


def _gauss_smooth(x: np.ndarray, sigma: float) -> np.ndarray:
    r = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(x, [(r, r)] + [(0, 0)] * (x.ndim - 1), mode="edge")
    out = np.empty_like(x)
    for i in range(x.shape[0]):
        out[i] = np.tensordot(k, pad[i:i + 2 * r + 1], axes=(0, 0))
    return out


def render_clip(
    rng: np.random.Generator,
    stroke: str,
    stride: float,
    backlift: float,
    duration: float,
    mishit: bool,
    pre_roll: float,
    post_roll: float,
    warp: float,
) -> tuple[np.ndarray, int]:
    """Canonical (T, J, 2) positions and the plant frame."""
    frames = KEYFRAMES[stroke]
    times = np.array([t for t, _ in frames])
    poses = np.array([[_keyframe_pose(stroke, i, stride, backlift, mishit)[n] for n in JOINTS] for i in range(len(frames))])
    poses = poses + rng.normal(0, 0.07, poses.shape) * (times[:, None, None] > 0)  # per-clip style jitter

    n_pre, n_stroke, n_post = int(pre_roll * FPS), int(duration * FPS), int(post_roll * FPS)
    u = np.linspace(0, 1, n_stroke) ** warp  # uneven tempo inside the stroke
    stroke_xy = np.stack(
        [np.stack([np.interp(u, times, poses[:, j, d]) for d in range(2)], axis=1) for j in range(len(JOINTS))], axis=1
    )
    xy = np.concatenate([np.repeat(stroke_xy[:1], n_pre, 0), stroke_xy, np.repeat(stroke_xy[-1:], n_post, 0)])
    xy = _gauss_smooth(xy, sigma=2.0)
    # idle sway in the stance
    xy[:, :, 0] += 0.015 * np.sin(np.arange(len(xy)) / FPS * 2 * np.pi * 0.7)[:, None]

    plant_t = frames[2][0]
    plant = n_pre + int(np.searchsorted(u, plant_t))
    return xy, plant


def to_raw(
    rng: np.random.Generator,
    xy: np.ndarray,
    height: float,
    facing: int,
    handedness: str,
    failure: str | None,
) -> np.ndarray:
    """Place a canonical skeleton in a 16:9 frame as MediaPipe-like (T, J, 3)."""
    T = xy.shape[0]
    cx = ASPECT * (0.42 if facing > 0 else 0.58)
    cy = 0.50
    raw = np.empty((T, len(JOINTS), 3))
    raw[:, :, 0] = cx + facing * xy[:, :, 0] * height
    raw[:, :, 1] = cy - xy[:, :, 1] * height
    raw[:, :, :2] += rng.normal(0, 0.03 * height, (T, len(JOINTS), 2))  # landmark jitter

    vis = rng.uniform(0.80, 0.99, (T, len(JOINTS)))
    far = [J[n] for n in JOINTS if n.startswith("r_")]
    vis[:, far] = rng.uniform(0.55, 0.95, (T, len(far)))
    if rng.random() < 0.35:  # a wrist disappears behind the body for a moment
        w = J["r_wrist"] if rng.random() < 0.6 else J["l_wrist"]
        start = int(rng.integers(0, max(1, T - 12)))
        vis[start:start + int(rng.integers(3, 12)), w] = rng.uniform(0.05, 0.3)
    if failure == "feet_cropped":
        cut = rng.uniform(0.05, 0.25)
        vis[int(cut * T):, [J["l_ankle"], J["r_ankle"]]] = rng.uniform(0.0, 0.2, (T - int(cut * T), 2))
    elif failure == "wrists_hidden":
        vis[:, [J["l_wrist"], J["r_wrist"]]] = rng.uniform(0.0, 0.45, (T, 2))
    raw[:, :, 2] = vis

    if handedness == "L":  # a left-hander's front side is their right side
        from .normalize import _SWAP

        raw = raw[:, _SWAP]
    return raw.astype(np.float32)


def generate(seed: int = 7, players: int = 5, sessions: int = 3, per_stroke: int = 4,
             first_session: date = date(2026, 12, 7), failure_rate: float = 0.03):
    """Generate the synthetic dataset. Returns (tracks by clip id, list of ClipMeta)."""
    rng = np.random.default_rng(seed)
    roster: list[Player] = []
    for p in range(players):
        roster.append(Player(
            player_id=f"P{p + 1}",
            handedness="L" if p == 3 else "R",
            stride={s: DEFAULT_STRIDE[s] * rng.uniform(0.80, 1.20) for s in STROKES},
            backlift=rng.uniform(-0.15, 0.15),
            tempo=rng.uniform(0.85, 1.2),
            height=rng.uniform(0.13, 0.16),
        ))

    tracks: dict[str, np.ndarray] = {}
    metas: list[ClipMeta] = []
    for pl in roster:
        for s in range(sessions):
            session_id = f"{pl.player_id}-S{s + 1}"
            recorded = first_session + timedelta(days=7 * s)
            facing = 1 if rng.random() < 0.7 else -1
            order = [st for st in STROKES for _ in range(per_stroke)]
            rng.shuffle(order)
            for k, stroke in enumerate(order):
                mishit = bool(rng.random() < 0.15)
                stride = pl.stride[stroke] + rng.normal(0, 0.2)
                if mishit:
                    stride *= 0.6
                stride = float(max(0.15, stride))
                tempo = float(pl.tempo * rng.uniform(0.82, 1.22))
                failure = None
                if rng.random() < failure_rate:
                    failure = "feet_cropped" if rng.random() < 0.5 else "wrists_hidden"
                xy, plant = render_clip(
                    rng, stroke, stride, pl.backlift, 1.3 * tempo, mishit,
                    pre_roll=rng.uniform(0.3, 0.7), post_roll=rng.uniform(0.2, 0.45), warp=rng.uniform(0.85, 1.18),
                )
                raw = to_raw(rng, xy, pl.height, facing, pl.handedness, failure)
                clip_id = f"{session_id}-C{k + 1:02d}"
                tracks[clip_id] = raw
                metas.append(ClipMeta(
                    clip_id, pl.player_id, session_id, s + 1, recorded.isoformat(), stroke, mishit,
                    round(stride, 3), round(tempo, 3), pl.handedness, "off" if facing > 0 else "leg",
                    FPS, raw.shape[0], plant, failure,
                ))
    return tracks, metas


def save(out_dir: str | Path, tracks: dict[str, np.ndarray], metas: list[ClipMeta]) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "tracks.npz", **tracks)
    (out / "manifest.json").write_text(json.dumps(
        {"synthetic": True, "note": "Generated by shotrecall_ml.synthetic. Not real players.",
         "clips": [asdict(m) for m in metas]}, indent=1))


def load(data_dir: str | Path) -> tuple[dict[str, np.ndarray], list[ClipMeta]]:
    d = Path(data_dir)
    with np.load(d / "tracks.npz") as z:
        tracks = {k: z[k] for k in z.files}
    metas = [ClipMeta(**m) for m in json.loads((d / "manifest.json").read_text())["clips"]]
    return tracks, metas
