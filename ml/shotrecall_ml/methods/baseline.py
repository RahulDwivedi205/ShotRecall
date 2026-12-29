"""Method A: cosine distance between average hip-centred poses."""

from __future__ import annotations

import numpy as np

from ..features import ClipFeatures

NAME = "A"
LABEL = "Mean pose (cosine)"


def distances(query: ClipFeatures, candidates: list[ClipFeatures]) -> np.ndarray:
    if not candidates:
        return np.zeros(0)
    q = query.mean_pose
    C = np.stack([c.mean_pose for c in candidates])
    sims = C @ q / (np.linalg.norm(C, axis=1) * np.linalg.norm(q) + 1e-9)
    return 1.0 - sims
