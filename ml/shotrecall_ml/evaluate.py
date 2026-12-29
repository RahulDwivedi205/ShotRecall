"""The evaluation protocol from the brief, as one reproducible script.

Splits
  * held-out session: sessions 1-2 train/tune, session 3 queries that player's
    sessions 1-2. The ranker is frozen before any session-3 query is run.
  * held-out batter: the ranker is retrained without one batter and tested on
    that batter's session-3 queries (leave-one-batter-out).

Metrics (manual stroke tags and coach labels are used for scoring only and
are never model inputs)
  * P@5: share of the top five with the query's stroke tag;
  * coach@3: share of queries with a coach-approved clip in the top three;
  * MRR: mean reciprocal rank of the first coach-approved clip.
Baseline "random same-tag": five random clips with the query's stroke tag.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import __version__
from .features import ClipFeatures, extract_features
from .methods import ranker as ranker_mod
from .search import Library
from .synthetic import ClipMeta, coach_useful

METHOD_LABELS = {
    "random": "Random same-tag clips",
    "A": "A  Mean pose (cosine)",
    "B": "B  Joint paths (DTW)",
    "C": "C  Trained ranker",
}
RANDOM_DRAWS = 200


@dataclass
class Query:
    meta: ClipMeta
    feats: ClipFeatures
    candidates: list[str]


def _features(tracks, metas) -> dict[str, ClipFeatures]:
    return {m.clip_id: extract_features(m.clip_id, tracks[m.clip_id], m.fps, m.handedness) for m in metas}


def _queries(metas, feats, test_session: int = 3) -> list[Query]:
    out = []
    for m in metas:
        if m.session_index != test_session or not feats[m.clip_id].quality.usable:
            continue
        cands = [c.clip_id for c in metas
                 if c.player_id == m.player_id and c.session_index < test_session and feats[c.clip_id].quality.usable]
        out.append(Query(m, feats[m.clip_id], cands))
    return out


def training_pairs(metas, feats, players: set[str], sessions=(1, 2)) -> tuple[np.ndarray, np.ndarray]:
    """Cross-session pairs (query in one session, candidate in another) for one or more players."""
    X, y = [], []
    by_id = {m.clip_id: m for m in metas}
    pool = [m for m in metas if m.player_id in players and m.session_index in sessions and feats[m.clip_id].quality.usable]
    for q in pool:
        for c in pool:
            if c.player_id != q.player_id or c.session_index == q.session_index:
                continue
            X.append(ranker_mod.pair_features(feats[q.clip_id], feats[c.clip_id]))
            y.append(int(coach_useful(by_id[q.clip_id], c)))
    return np.array(X), np.array(y)


def _score_ranking(q: ClipMeta, ranked: list[ClipMeta]) -> dict:
    p5 = np.mean([c.stroke == q.stroke for c in ranked[:5]]) if ranked else 0.0
    useful = [coach_useful(q, c) for c in ranked]
    first = next((i for i, u in enumerate(useful) if u), None)
    return {"p5": float(p5), "coach3": float(any(useful[:3])), "rr": 0.0 if first is None else 1.0 / (first + 1)}


def _random_same_tag(q: Query, by_id: dict[str, ClipMeta], rng: np.random.Generator) -> dict:
    same = [by_id[c] for c in q.candidates if by_id[c].stroke == q.meta.stroke]
    if not same:
        return {"p5": 0.0, "coach3": 0.0, "rr": 0.0}
    runs = []
    for _ in range(RANDOM_DRAWS):
        order = rng.permutation(len(same))[:5]
        runs.append(_score_ranking(q.meta, [same[i] for i in order]))
    return {k: float(np.mean([r[k] for r in runs])) for k in runs[0]}


def _aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {"p5": None, "coach3": None, "mrr": None, "n": 0}
    return {
        "p5": round(float(np.mean([r["p5"] for r in rows])), 3),
        "coach3": round(float(np.mean([r["coach3"] for r in rows])), 3),
        "mrr": round(float(np.mean([r["rr"] for r in rows])), 3),
        "n": len(rows),
    }


def run(tracks: dict[str, np.ndarray], metas: list[ClipMeta], seed: int = 0, out_dir: str | Path | None = None,
        model_path: str | Path | None = None) -> dict:
    rng = np.random.default_rng(seed)
    by_id = {m.clip_id: m for m in metas}
    feats = _features(tracks, metas)
    queries = _queries(metas, feats)
    players = sorted({m.player_id for m in metas})

    # --- train C on sessions 1-2 of every player, frozen before session-3 queries
    X, y = training_pairs(metas, feats, set(players))
    ranker = ranker_mod.fit(X, y, meta={"trained_on": "sessions 1-2, all players", "pairs": int(len(y)),
                                        "positives": int(y.sum()), "ml_version": __version__})

    # --- leave-one-batter-out rankers, trained before looking at that batter
    lobo = {p: ranker_mod.fit(*training_pairs(metas, feats, set(players) - {p})) for p in players}

    per_query: dict[str, dict[str, list]] = {"held_out_session": defaultdict(list), "held_out_batter": defaultdict(list)}
    detail: list[dict] = []
    for q in queries:
        lib = Library({c: feats[c] for c in q.candidates}, ranker)
        row = {"query": q.meta.clip_id, "player": q.meta.player_id, "stroke": q.meta.stroke, "mishit": q.meta.mishit}
        rand = _random_same_tag(q, by_id, rng)
        for split in per_query:
            per_query[split]["random"].append(rand)
        for method in ("A", "B", "C"):
            results = lib.search(q.feats, method, k=5)
            ranked = [by_id[r.clip_id] for r in results]
            s = _score_ranking(q.meta, ranked)
            per_query["held_out_session"][method].append(s)
            row[method] = {"top5": [r.clip_id for r in results], **s}
            if method == "C":
                lib.ranker = lobo[q.meta.player_id]
                s2 = _score_ranking(q.meta, [by_id[r.clip_id] for r in lib.search(q.feats, "C", k=5)])
                per_query["held_out_batter"]["C"].append(s2)
                row["C_held_out_batter"] = s2
                lib.ranker = ranker
            else:
                per_query["held_out_batter"][method].append(s)  # untrained methods: same numbers
        detail.append(row)

    summary = {split: {m: _aggregate(rows) for m, rows in methods.items()} for split, methods in per_query.items()}
    b, c = summary["held_out_session"]["B"], summary["held_out_session"]["C"]
    retained = bool(c["coach3"] > b["coach3"] and c["mrr"] >= b["mrr"] and c["p5"] >= b["p5"] - 0.02)
    ranker.meta["retained"] = retained
    ranker.meta["reason"] = (
        f"coach@3 {c['coach3']} vs B {b['coach3']}, MRR {c['mrr']} vs B {b['mrr']}, P@5 {c['p5']} vs B {b['p5']}"
    )

    best = "C" if retained else "B"
    breakdown = {"by_stroke": defaultdict(list), "by_player": defaultdict(list)}
    for row in detail:
        breakdown["by_stroke"][row["stroke"]].append(row[best])
        breakdown["by_player"][row["player"]].append(row[best])
    breakdown = {k: {g: _aggregate(rows) for g, rows in sorted(v.items())} for k, v in breakdown.items()}

    failures = []
    for row in detail:
        top = row[best]["top5"]
        if not top:
            continue
        q, t = by_id[row["query"]], by_id[top[0]]
        if not coach_useful(q, t):
            why = "different stroke" if t.stroke != q.stroke else f"footwork differs by {abs(q.stride - t.stride):.2f} torso lengths"
            failures.append({"query": q.clip_id, "query_stroke": q.stroke, "query_mishit": q.mishit,
                             "top1": t.clip_id, "top1_stroke": t.stroke, "top1_mishit": t.mishit, "why": why})

    rejected = [{"clip": m.clip_id, "problems": feats[m.clip_id].quality.problems}
                for m in metas if not feats[m.clip_id].quality.usable]
    answerable = sum(any(coach_useful(q.meta, by_id[c]) for c in q.candidates) for q in queries)
    report = {
        "synthetic": all(m.synthetic for m in metas),
        "ml_version": __version__,
        "counts": {"clips": len(metas), "players": len(players), "failed_pose_quality": len(rejected),
                   "queries": len(queries), "queries_with_a_coach_approved_candidate": answerable,
                   "ranker_training_pairs": int(len(y)), "ranker_positive_pairs": int(y.sum())},
        "summary": summary,
        "ranker": {"retained": retained, "reason": ranker.meta["reason"],
                   "weights": dict(zip(ranker_mod.FEATURE_NAMES, np.round(ranker.coef, 3).tolist()))},
        "best_method": best,
        "breakdown": breakdown,
        "failures": failures,
        "rejected_clips": rejected,
        "time_to_three_clips": "pending: measured in the pilot (see docs/pilot.md)",
        "queries": detail,
    }
    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "results.json").write_text(json.dumps(report, indent=1))
        (out / "results.md").write_text(to_markdown(report))
    if model_path:
        ranker.save(model_path)
    return report


def _pct(x) -> str:
    return "–" if x is None else f"{x * 100:.0f}%"


def to_markdown(r: dict) -> str:
    c = r["counts"]
    lines = [
        "# ShotRecall evaluation",
        "",
        "> **Synthetic data.** These numbers come from generated pose tracks, not real players. "
        "They show that the pipeline and the protocol work; they say nothing yet about real footage."
        if r["synthetic"] else "> Real pilot data.",
        "",
        f"{c['clips']} clips from {c['players']} batters; {c['failed_pose_quality']} failed the pose-quality gate; "
        f"{c['queries']} session-3 queries, each searched against the same batter's sessions 1-2; "
        f"only {c['queries_with_a_coach_approved_candidate']} of them have any coach-approved clip to find, "
        "which caps coach@3 for every method.",
        "",
    ]
    for split, title in (("held_out_session", "Held-out session"), ("held_out_batter", "Held-out batter (ranker retrained without the query's batter)")):
        lines += [f"## {title}", "", "| Method | P@5 same stroke | Coach-approved in top 3 | MRR |", "|---|---|---|---|"]
        for m in ("random", "A", "B", "C"):
            s = r["summary"][split][m]
            lines.append(f"| {METHOD_LABELS[m]} | {_pct(s['p5'])} | {_pct(s['coach3'])} | {s['mrr']:.2f} |")
        lines.append("")
    k = r["ranker"]
    lines += [f"**Ranker C {'retained' if k['retained'] else 'not retained'}**: {k['reason']}. "
              f"Trained on {c['ranker_training_pairs']} cross-session pairs ({c['ranker_positive_pairs']} positive).", ""]
    best = r["best_method"]
    lines += [f"## Errors by stroke and batter (method {best})", "", "| Group | P@5 | Coach@3 | MRR | Queries |", "|---|---|---|---|---|"]
    for kind in ("by_stroke", "by_player"):
        for g, s in r["breakdown"][kind].items():
            lines.append(f"| {g} | {_pct(s['p5'])} | {_pct(s['coach3'])} | {s['mrr']:.2f} | {s['n']} |")
    lines += ["", f"## Where method {best} was wrong ({len(r['failures'])} queries with an unhelpful top result)", ""]
    for f in r["failures"]:
        lines.append(f"- `{f['query']}` ({f['query_stroke']}{', mishit' if f['query_mishit'] else ''}) → "
                     f"`{f['top1']}` ({f['top1_stroke']}{', mishit' if f['top1_mishit'] else ''}): {f['why']}")
    lines += ["", "## Clips rejected by the quality gate", ""]
    lines += [f"- `{x['clip']}`: {' '.join(x['problems'])}" for x in r["rejected_clips"]]
    lines += ["", f"Time to find three clips vs manual search: {r['time_to_three_clips']}.", ""]
    return "\n".join(lines)
