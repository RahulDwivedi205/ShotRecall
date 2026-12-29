"""The 13-joint skeleton ShotRecall works with.

Every pose track is a float32 array of shape (T, J, 3): x, y in image-normalised
coordinates (x to the right, y down, 0..1) and a visibility score in 0..1.

MediaPipe returns 33 landmarks; we keep the 13 that are reliable from a side-on
phone camera. The bat itself is not tracked: the wrist path is the bat's proxy.
"""

from __future__ import annotations

JOINTS: tuple[str, ...] = (
    "nose",
    "l_shoulder", "r_shoulder",
    "l_elbow", "r_elbow",
    "l_wrist", "r_wrist",
    "l_hip", "r_hip",
    "l_knee", "r_knee",
    "l_ankle", "r_ankle",
)
J = {name: i for i, name in enumerate(JOINTS)}
N_JOINTS = len(JOINTS)

# MediaPipe Pose landmark index for each of our joints.
MEDIAPIPE_INDEX: tuple[int, ...] = (0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)

BONES: tuple[tuple[str, str], ...] = (
    ("l_shoulder", "r_shoulder"),
    ("l_shoulder", "l_elbow"), ("l_elbow", "l_wrist"),
    ("r_shoulder", "r_elbow"), ("r_elbow", "r_wrist"),
    ("l_shoulder", "l_hip"), ("r_shoulder", "r_hip"),
    ("l_hip", "r_hip"),
    ("l_hip", "l_knee"), ("l_knee", "l_ankle"),
    ("r_hip", "r_knee"), ("r_knee", "r_ankle"),
)

# Joints whose paths the sequence search compares (brief, method B).
PATH_JOINTS: tuple[str, ...] = (
    "l_wrist", "r_wrist",
    "l_knee", "r_knee",
    "l_ankle", "r_ankle",
    "l_shoulder", "r_shoulder",
)
PATH_INDEX: tuple[int, ...] = tuple(J[n] for n in PATH_JOINTS)

# Joints that must be visible for a clip to be indexed at all.
CRITICAL_JOINTS: tuple[str, ...] = ("l_wrist", "r_wrist", "l_ankle", "r_ankle")

VISIBILITY_THRESHOLD = 0.5
