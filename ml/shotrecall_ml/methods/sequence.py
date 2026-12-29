"""Method B: DTW over wrist, knee, ankle and shoulder paths."""

from __future__ import annotations

import numpy as np

from ..dtw import dtw_distances
from ..features import ClipFeatures

NAME = "B"
LABEL = "Joint paths (DTW)"


def distances(query: ClipFeatures, candidates: list[ClipFeatures]) -> np.ndarray:
    if not candidates:
        return np.zeros(0)
    C = np.stack([c.path for c in candidates])
    CV = np.stack([c.path_visible for c in candidates])
    return dtw_distances(query.path, query.path_visible, C, CV)
