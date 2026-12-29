"""Multivariate dynamic time warping with hidden-joint masking.

Frames are compared joint by joint, using only the joints visible in both
frames. The DP is vectorised across candidates, so one query against a whole
library costs ~L*L numpy operations rather than N*L*L Python ones.
"""

from __future__ import annotations

import numpy as np

from .skeleton import PATH_JOINTS

# Wrists stand in for the bat, ankles carry the footwork: weight them up.
JOINT_WEIGHTS = np.array(
    [{"l_wrist": 2.0, "r_wrist": 2.0, "l_ankle": 1.5, "r_ankle": 1.5}.get(n, 1.0) for n in PATH_JOINTS]
)
HIDDEN_PENALTY = 4.0  # frame cost when the two frames share no visible joint
BAND = 0.25  # Sakoe-Chiba band as a fraction of sequence length


def frame_costs(q: np.ndarray, qv: np.ndarray, c: np.ndarray, cv: np.ndarray, weights=JOINT_WEIGHTS) -> np.ndarray:
    """Pairwise frame costs.

    q: (L, P, 2), qv: (L, P); c: (N, M, P, 2), cv: (N, M, P).
    Returns (N, L, M).
    """
    q0 = np.nan_to_num(q)[None, :, None]  # (1, L, 1, P, 2)
    c0 = np.nan_to_num(c)[:, None]  # (N, 1, M, P, 2)
    sq = np.sum((q0 - c0) ** 2, axis=-1)  # (N, L, M, P)
    both = (qv[None, :, None] & cv[:, None]).astype(float) * weights
    denom = both.sum(axis=-1)
    num = (sq * both).sum(axis=-1)
    return np.where(denom > 0, num / np.maximum(denom, 1e-9), HIDDEN_PENALTY)


def _accumulate(cost: np.ndarray, band: float = BAND) -> np.ndarray:
    """DTW accumulated cost for a batch: cost (N, L, M) -> D (N, L+1, M+1)."""
    N, L, M = cost.shape
    w = max(int(np.ceil(band * max(L, M))), abs(L - M))
    D = np.full((N, L + 1, M + 1), np.inf)
    D[:, 0, 0] = 0.0
    for i in range(1, L + 1):
        centre = int(round(i * M / L))
        for j in range(max(1, centre - w), min(M, centre + w) + 1):
            best = np.minimum(np.minimum(D[:, i - 1, j - 1], D[:, i - 1, j]), D[:, i, j - 1])
            D[:, i, j] = cost[:, i - 1, j - 1] + best
    return D


def dtw_distances(q, qv, c, cv, weights=JOINT_WEIGHTS) -> np.ndarray:
    """Normalised DTW distance from one query to N candidates. Returns (N,)."""
    if len(c) == 0:
        return np.zeros(0)
    cost = frame_costs(q, qv, c, cv, weights)
    D = _accumulate(cost)
    L, M = cost.shape[1:]
    return D[:, L, M] / (L + M)


def dtw_path(q, qv, c, cv, weights=JOINT_WEIGHTS) -> tuple[float, list[tuple[int, int]]]:
    """Distance and optimal alignment path for one pair."""
    cost = frame_costs(q, qv, c[None], cv[None], weights)
    D = _accumulate(cost)[0]
    L, M = cost.shape[1:]
    i, j = L, M
    path = [(i - 1, j - 1)]
    while (i, j) != (1, 1):
        steps = ((i - 1, j - 1), (i - 1, j), (i, j - 1))
        i, j = min((s for s in steps if s[0] >= 1 and s[1] >= 1), key=lambda s: D[s])
        path.append((i - 1, j - 1))
    path.reverse()
    return float(D[L, M] / (L + M)), path
