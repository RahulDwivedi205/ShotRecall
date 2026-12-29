"""Rank a library of indexed clips against one query clip."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .features import ClipFeatures
from .methods import baseline, sequence
from .methods.ranker import Ranker

METHODS = {"A": baseline.LABEL, "B": sequence.LABEL, "C": "Trained ranker"}


@dataclass
class Result:
    clip_id: str
    distance: float
    rank: int


@dataclass
class Library:
    clips: dict[str, ClipFeatures] = field(default_factory=dict)
    ranker: Ranker | None = None

    def add(self, f: ClipFeatures) -> None:
        self.clips[f.clip_id] = f

    def distances(self, query: ClipFeatures, candidates: list[ClipFeatures], method: str) -> np.ndarray:
        if method == "A":
            return baseline.distances(query, candidates)
        if method == "B":
            return sequence.distances(query, candidates)
        if method == "C":
            if self.ranker is None:
                raise ValueError("method C needs a trained ranker")
            return self.ranker.distances(query, candidates)
        raise ValueError(f"unknown method {method!r}")

    def search(
        self,
        query: ClipFeatures,
        method: str = "B",
        k: int = 5,
        candidate_ids: list[str] | None = None,
        exclude: set[str] | None = None,
    ) -> list[Result]:
        """Top-k closest usable clips. The query itself and excluded ids never appear."""
        exclude = set(exclude or ()) | {query.clip_id}
        ids = candidate_ids if candidate_ids is not None else list(self.clips)
        pool = [self.clips[i] for i in ids if i not in exclude and i in self.clips and self.clips[i].quality.usable]
        if not pool:
            return []
        d = self.distances(query, pool, method)
        order = np.argsort(d, kind="stable")[:k]
        return [Result(pool[i].clip_id, float(d[i]), r + 1) for r, i in enumerate(order)]
