import pytest

from shotrecall_ml.features import extract_features
from shotrecall_ml.search import Library


@pytest.fixture(scope="module")
def library(dataset):
    tracks, metas = dataset
    lib = Library()
    for m in metas:
        if m.player_id == "P1":
            lib.add(extract_features(m.clip_id, tracks[m.clip_id], m.fps, m.handedness))
    return lib, {m.clip_id: m for m in metas}


@pytest.mark.parametrize("method", ["A", "B"])
def test_search_never_returns_the_query_or_excluded(library, method):
    lib, _ = library
    q = next(iter(lib.clips.values()))
    excluded = {r.clip_id for r in lib.search(q, method, k=2)}
    results = lib.search(q, method, k=5, exclude=excluded)
    ids = [r.clip_id for r in results]
    assert q.clip_id not in ids and not excluded & set(ids)
    assert [r.rank for r in results] == [1, 2, 3, 4, 5]
    assert all(a.distance <= b.distance for a, b in zip(results, results[1:]))


def test_sequence_search_mostly_finds_the_same_stroke(library):
    lib, meta = library
    hits = total = 0
    for q in lib.clips.values():
        if not q.quality.usable:
            continue
        for r in lib.search(q, "B", k=5):
            hits += meta[r.clip_id].stroke == meta[q.clip_id].stroke
            total += 1
    assert hits / total > 0.8


def test_method_c_requires_a_ranker(library):
    lib, _ = library
    with pytest.raises(ValueError):
        lib.search(next(iter(lib.clips.values())), "C")
