"""Method C: a small regularised logistic regression over pair features.

Features for (query, candidate): per-joint distance along the DTW alignment,
joint-angle differences, the tempo (speed) ratio, and the A and B distances.
Kept only if it beats method B on held-out data (see evaluate.py).
The model is stored as plain JSON so the API can score without scikit-learn.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..dtw import dtw_path
from ..features import ANGLES, ClipFeatures
from ..skeleton import PATH_JOINTS
from . import baseline

NAME = "C"
LABEL = "Trained ranker"

FEATURE_NAMES: list[str] = (
    [f"path_{n}" for n in PATH_JOINTS]
    + [f"angle_{a[0]}" for a in ANGLES]
    + ["log_speed_ratio", "dist_A", "dist_B"]
)


def pair_features(q: ClipFeatures, c: ClipFeatures) -> np.ndarray:
    dist_b, path = dtw_path(q.path, q.path_visible, c.path, c.path_visible)
    qi = np.array([p[0] for p in path])
    ci = np.array([p[1] for p in path])

    a, b = q.path[qi], c.path[ci]  # (K, P, 2)
    both = q.path_visible[qi] & c.path_visible[ci]
    d = np.linalg.norm(np.nan_to_num(a) - np.nan_to_num(b), axis=-1)
    per_joint = np.where(both.any(axis=0), (d * both).sum(axis=0) / np.maximum(both.sum(axis=0), 1), 2.0)

    da = np.abs(q.angles[qi] - c.angles[ci])
    angle = np.nan_to_num(np.nanmean(np.where(np.isfinite(da), da, np.nan), axis=0), nan=np.pi / 2) \
        if np.isfinite(da).any() else np.full(len(ANGLES), np.pi / 2)

    speed = abs(np.log(max(q.active_seconds, 1e-3) / max(c.active_seconds, 1e-3)))
    dist_a = float(baseline.distances(q, [c])[0])
    return np.concatenate([per_joint, angle, [speed, dist_a, dist_b]]).astype(float)


@dataclass
class Ranker:
    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray
    intercept: float
    meta: dict

    def score(self, X: np.ndarray) -> np.ndarray:
        """Probability that each pair is a useful comparison."""
        z = ((X - self.mean) / self.scale) @ self.coef + self.intercept
        return 1.0 / (1.0 + np.exp(-z))

    def distances(self, query: ClipFeatures, candidates: list[ClipFeatures]) -> np.ndarray:
        if not candidates:
            return np.zeros(0)
        X = np.stack([pair_features(query, c) for c in candidates])
        return 1.0 - self.score(X)

    def to_json(self) -> dict:
        return {
            "features": FEATURE_NAMES,
            "mean": self.mean.tolist(),
            "scale": self.scale.tolist(),
            "coef": self.coef.tolist(),
            "intercept": self.intercept,
            "meta": self.meta,
        }

    @classmethod
    def from_json(cls, d: dict) -> "Ranker":
        if d.get("features") != FEATURE_NAMES:
            raise ValueError("ranker was trained on a different feature set")
        return cls(np.array(d["mean"]), np.array(d["scale"]), np.array(d["coef"]), float(d["intercept"]), d.get("meta", {}))

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_json(), indent=2))

    @classmethod
    def load(cls, path: str | Path) -> "Ranker":
        return cls.from_json(json.loads(Path(path).read_text()))


def fit(X: np.ndarray, y: np.ndarray, C: float = 0.5, meta: dict | None = None) -> Ranker:
    from sklearn.linear_model import LogisticRegression

    mean = X.mean(axis=0)
    scale = X.std(axis=0) + 1e-6
    import inspect

    # scikit-learn >= 1.10 renames the inverse regularisation C to alpha = 1 / C.
    reg = {"alpha": 1.0 / C} if "alpha" in inspect.signature(LogisticRegression).parameters else {"C": C}
    model = LogisticRegression(**reg, class_weight="balanced", max_iter=2000)
    model.fit((X - mean) / scale, y)
    return Ranker(mean, scale, model.coef_[0], float(model.intercept_[0]), meta or {})

