"""Retrain ranker C from batters' feedback: ``python -m shotrecall_api.train``.

"Useful" marks are positive pairs and "Not relevant" marks are negative pairs:
exactly the confusing same-stroke pairs the brief asks for. The synthetic
coach pairs act as a prior so a small feedback set still trains.

Kept only if it beats method B. Both are scored on feedback pairs the ranker
never saw, by grouped cross-validation over query clips: pairs from one query
never sit on both sides of a split. The score is AUC (does it rank useful
above not relevant).
"""

from __future__ import annotations

import argparse
import warnings
from pathlib import Path

import numpy as np
from shotrecall_ml.methods import ranker as ranker_mod
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import index
from .config import get_settings
from .db import SessionLocal, init_db
from .models import Clip, Feedback, User

DIST_B = ranker_mod.FEATURE_NAMES.index("dist_B")


def feedback_pairs(db: Session) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pair features, labels (1 = useful) and query ids for every usable feedback row."""
    X, y, groups = [], [], []
    for fb in db.scalars(select(Feedback)):
        q, m = db.get(Clip, fb.query_clip_id), db.get(Clip, fb.match_clip_id)
        if not q or not m or q.status != "ready" or m.status != "ready":
            continue
        hand = db.get(User, fb.user_id).handedness
        X.append(ranker_mod.pair_features(index.features_for(q, hand), index.features_for(m, hand)))
        y.append(int(fb.label == "useful"))
        groups.append(fb.query_clip_id)
    return np.array(X).reshape(-1, len(ranker_mod.FEATURE_NAMES)), np.array(y), np.array(groups)


def synthetic_prior() -> tuple[np.ndarray, np.ndarray]:
    from shotrecall_ml import evaluate, synthetic

    tracks, metas = synthetic.generate()
    feats = evaluate._features(tracks, metas)
    return evaluate.training_pairs(metas, feats, {m.player_id for m in metas})


def _auc(y: np.ndarray, score: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(y, score))


def train(db: Session, out: Path, min_labels: int = 20, use_prior: bool = True) -> dict:
    from sklearn.model_selection import GroupKFold

    X, y, groups = feedback_pairs(db)
    if len(y) < min_labels:
        raise ValueError(f"Need at least {min_labels} feedback labels to retrain; found {len(y)}.")
    if y.min() == y.max():
        raise ValueError("Feedback has only one kind of label; mark some matches useful and some not relevant.")

    Xp, yp = synthetic_prior() if use_prior else (np.empty((0, X.shape[1])), np.empty(0, int))

    # Held-out comparison of C vs B on feedback pairs, grouped by query clip.
    n_groups = len(set(groups))
    scores_c = np.zeros(len(y))
    if n_groups >= 2:
        for tr, te in GroupKFold(n_splits=min(5, n_groups)).split(X, y, groups):
            Xt, yt = np.vstack([Xp, X[tr]]), np.concatenate([yp, y[tr]])
            if yt.min() == yt.max():
                scores_c[te] = -X[te, DIST_B]
                continue
            scores_c[te] = ranker_mod.fit(Xt, yt).score(X[te])
        auc_c = _auc(y, scores_c)
    else:
        auc_c = float("nan")
    auc_b = _auc(y, -X[:, DIST_B])
    retained = bool(np.isfinite(auc_c) and auc_c > auc_b)

    final = ranker_mod.fit(np.vstack([Xp, X]), np.concatenate([yp, y]), meta={
        "trained_on": "batter feedback" + (" + synthetic coach pairs" if use_prior else ""),
        "feedback_pairs": int(len(y)),
        "feedback_useful": int(y.sum()),
        "prior_pairs": int(len(yp)),
        "held_out_auc_C": round(auc_c, 3),
        "held_out_auc_B": round(auc_b, 3),
        "retained": retained,
        "reason": f"held-out AUC on feedback: C {auc_c:.3f} vs B {auc_b:.3f} ({n_groups} query clips)",
    })
    out.parent.mkdir(parents=True, exist_ok=True)
    final.save(out)
    index.ranker.cache_clear()
    return final.meta


def main() -> None:
    warnings.filterwarnings("ignore", category=FutureWarning)
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=get_settings().ranker_path)
    p.add_argument("--min-labels", type=int, default=20)
    p.add_argument("--no-prior", action="store_true", help="train on feedback only")
    a = p.parse_args()
    init_db()
    with SessionLocal() as db:
        try:
            meta = train(db, a.out, a.min_labels, not a.no_prior)
        except ValueError as e:
            raise SystemExit(str(e)) from None
    print(f"ranker written to {a.out}: {'kept' if meta['retained'] else 'NOT kept'}. {meta['reason']}")


if __name__ == "__main__":
    main()
