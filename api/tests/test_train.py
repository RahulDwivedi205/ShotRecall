import json

import pytest


@pytest.fixture()
def fresh_demo(client):
    from shotrecall_api.seed import seed

    seed()
    body = client.post("/auth/demo").json()
    return {"Authorization": f"Bearer {body['token']}"}


def _label(client, h, queries, k=20):
    """Simulate a batter: same stroke tag = useful, otherwise not relevant."""
    n = 0
    for q in queries:
        res = client.get(f"/clips/{q['id']}/similar", params={"k": k}, headers=h).json()["results"]
        for r in res:
            label = "useful" if r["clip"]["stroke_tag"] == q["stroke_tag"] else "irrelevant"
            client.post("/feedback", headers=h, json={"query_clip_id": q["id"], "match_clip_id": r["clip"]["id"], "label": label})
            n += 1
    return n


def test_retrain_from_feedback_writes_a_ranker_with_a_retention_decision(client, fresh_demo, tmp_path):
    from shotrecall_api.db import SessionLocal
    from shotrecall_api.train import train

    clips = client.get("/clips", headers=fresh_demo).json()
    latest = max(c["session"]["recorded_on"] for c in clips)
    queries = [c for c in clips if c["session"]["recorded_on"] == latest and c["status"] == "ready"][:4]
    assert _label(client, fresh_demo, queries) >= 40

    out = tmp_path / "ranker.json"
    with SessionLocal() as db:
        meta = train(db, out, min_labels=20, use_prior=False)
    saved = json.loads(out.read_text())
    assert saved["meta"]["feedback_pairs"] >= 40
    assert 0 <= meta["held_out_auc_B"] <= 1 and 0 <= meta["held_out_auc_C"] <= 1
    assert isinstance(meta["retained"], bool) and "AUC" in meta["reason"]


def test_retrain_refuses_with_too_few_labels(client, fresh_demo, tmp_path):
    from shotrecall_api.db import SessionLocal
    from shotrecall_api.train import train

    with SessionLocal() as db, pytest.raises(ValueError, match="at least"):
        train(db, tmp_path / "r.json", min_labels=20, use_prior=False)
