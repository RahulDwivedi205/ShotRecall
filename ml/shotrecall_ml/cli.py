"""Command line: generate synthetic data, review top-five results, run the evaluation.

    shotrecall generate --out data/synthetic
    shotrecall search --data data/synthetic --clip P1-S3-C01 --method B
    shotrecall eval --data data/synthetic --out docs/evaluation --model ml/models/ranker.json
"""

from __future__ import annotations

import argparse
import sys
import warnings

from . import evaluate, synthetic
from .features import extract_features
from .methods.ranker import Ranker
from .search import METHODS, Library


def _generate(a) -> int:
    tracks, metas = synthetic.generate(seed=a.seed)
    synthetic.save(a.out, tracks, metas)
    print(f"wrote {len(metas)} synthetic clips to {a.out}")
    return 0


def _search(a) -> int:
    tracks, metas = synthetic.load(a.data)
    by_id = {m.clip_id: m for m in metas}
    if a.clip not in by_id:
        print(f"unknown clip {a.clip}", file=sys.stderr)
        return 2
    q = by_id[a.clip]
    pool = [m for m in metas if m.player_id == q.player_id and m.session_id != q.session_id]
    lib = Library(ranker=Ranker.load(a.model) if a.method == "C" else None)
    for m in pool:
        lib.add(extract_features(m.clip_id, tracks[m.clip_id], m.fps, m.handedness))
    qf = extract_features(q.clip_id, tracks[q.clip_id], q.fps, q.handedness)
    if not qf.quality.usable:
        print("query rejected by the quality gate: " + " ".join(qf.quality.problems))
        return 1
    print(f"query {q.clip_id}  {q.stroke}{' (mishit)' if q.mishit else ''}  stride {q.stride:.2f}  [{METHODS[a.method]}]")
    print(f"{'#':>2}  {'clip':<12} {'date':<10}  {'stroke':<8} {'mishit':<6} {'stride':>6}  {'distance':>8}  coach")
    for r in lib.search(qf, a.method, k=a.k):
        m = by_id[r.clip_id]
        ok = "yes" if synthetic.coach_useful(q, m) else "-"
        print(f"{r.rank:>2}  {m.clip_id:<12} {m.recorded_on:<10}  {m.stroke:<8} {str(m.mishit):<6} {m.stride:>6.2f}  {r.distance:>8.3f}  {ok}")
    return 0


def _eval(a) -> int:
    tracks, metas = synthetic.load(a.data)
    r = evaluate.run(tracks, metas, seed=a.seed, out_dir=a.out, model_path=a.model)
    print(evaluate.to_markdown(r).split("## Errors")[0])
    return 0


def main(argv: list[str] | None = None) -> int:
    warnings.filterwarnings("ignore", category=FutureWarning)
    p = argparse.ArgumentParser(prog="shotrecall")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="write the synthetic dataset")
    g.add_argument("--out", default="data/synthetic")
    g.add_argument("--seed", type=int, default=7)
    g.set_defaults(fn=_generate)

    s = sub.add_parser("search", help="print the closest clips to one clip")
    s.add_argument("--data", default="data/synthetic")
    s.add_argument("--clip", required=True)
    s.add_argument("--method", choices=list(METHODS), default="B")
    s.add_argument("--model", default="ml/models/ranker.json")
    s.add_argument("-k", type=int, default=5)
    s.set_defaults(fn=_search)

    e = sub.add_parser("eval", help="run the full evaluation protocol")
    e.add_argument("--data", default="data/synthetic")
    e.add_argument("--out", default="docs/evaluation")
    e.add_argument("--model", default="ml/models/ranker.json")
    e.add_argument("--seed", type=int, default=0)
    e.set_defaults(fn=_eval)

    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
