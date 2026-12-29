import warnings

from shotrecall_ml import evaluate, synthetic


def test_protocol_runs_and_reports_every_method(tmp_path):
    warnings.filterwarnings("ignore", category=FutureWarning)
    tracks, metas = synthetic.generate(seed=11, players=3, sessions=3, per_stroke=2)
    r = evaluate.run(tracks, metas, out_dir=tmp_path, model_path=tmp_path / "ranker.json")
    for split in ("held_out_session", "held_out_batter"):
        assert set(r["summary"][split]) == {"random", "A", "B", "C"}
    assert r["counts"]["queries"] > 0
    assert r["synthetic"] is True
    md = (tmp_path / "results.md").read_text()
    assert "Synthetic data" in md and "Random same-tag" in md
    assert (tmp_path / "ranker.json").exists()


def test_queries_only_search_earlier_sessions_of_the_same_batter():
    tracks, metas = synthetic.generate(seed=11, players=2, sessions=3, per_stroke=1)
    feats = evaluate._features(tracks, metas)
    by_id = {m.clip_id: m for m in metas}
    for q in evaluate._queries(metas, feats):
        assert q.meta.clip_id not in q.candidates
        assert all(by_id[c].player_id == q.meta.player_id and by_id[c].session_index < 3 for c in q.candidates)
