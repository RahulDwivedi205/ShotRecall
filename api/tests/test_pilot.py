def _h(client, email):
    r = client.post("/auth/signup", json={"email": email, "name": "Researcher", "password": "longenough1"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_first_method_alternates_and_medians_are_computed(client):
    h = _h(client, "pilot1@example.com")
    firsts = [client.post("/pilot/participants", headers=h, json={"name": f"P{i}"}).json() for i in range(5)]
    assert [p["first_method"] for p in firsts] == ["manual", "shotrecall", "manual", "shotrecall", "manual"]
    for p, (manual, app) in zip(firsts, [(120, 30), (90, 25), (200, 40), (60, 20), (150, 35)]):
        client.post("/pilot/trials", headers=h, json={"participant_id": p["id"], "method": "manual", "seconds": manual})
        client.post("/pilot/trials", headers=h, json={"participant_id": p["id"], "method": "shotrecall", "seconds": app,
                                                      "changed_practice": True})
    s = client.get("/pilot", headers=h).json()["summary"]
    assert s["median_seconds_manual"] == 120 and s["median_seconds_shotrecall"] == 30
    assert s["speedup"] == 4.0 and s["changed_practice"] == 5
    assert s["decision_rule"].startswith("Waiting")


def test_decision_rule_asks_for_interviews_when_fewer_than_three_return(client):
    h = _h(client, "pilot2@example.com")
    ids = [client.post("/pilot/participants", headers=h, json={"name": f"P{i}"}).json()["id"] for i in range(5)]
    for i, pid in enumerate(ids):
        client.patch(f"/pilot/participants/{pid}", headers=h, json={"returned": i < 2})
    assert "Interview" in client.get("/pilot", headers=h).json()["summary"]["decision_rule"]
    client.patch(f"/pilot/participants/{ids[2]}", headers=h, json={"returned": True})
    assert "Carry on" in client.get("/pilot", headers=h).json()["summary"]["decision_rule"]


def test_app_measures_time_to_third_comparison(client):
    h = _h(client, "pilot3@example.com")
    client.post("/events", headers=h, json={"kind": "search_opened", "payload": {"query": "q1"}})
    for _ in range(3):
        client.post("/events", headers=h, json={"kind": "comparison_opened", "payload": {"query": "q1"}})
    t = client.get("/pilot", headers=h).json()["summary"]["app_measured_time_to_three"]
    assert t is not None and t >= 0


def test_participants_are_private(client):
    a, b = _h(client, "pilot4@example.com"), _h(client, "pilot5@example.com")
    pid = client.post("/pilot/participants", headers=a, json={"name": "X"}).json()["id"]
    assert client.patch(f"/pilot/participants/{pid}", headers=b, json={"returned": True}).status_code == 404
    assert client.get("/pilot", headers=b).json()["participants"] == []


def test_a_new_search_restarts_the_clock(client):
    from datetime import timedelta

    from shotrecall_api.db import SessionLocal
    from shotrecall_api.models import UsageEvent, User, now

    h = _h(client, "pilot6@example.com")
    uid = client.get("/auth/me", headers=h).json()["id"]
    t0 = now() - timedelta(days=2)
    with SessionLocal() as db:
        db.add(UsageEvent(user_id=uid, kind="search_opened", payload={"query": "q"}, created_at=t0))
        db.add(UsageEvent(user_id=uid, kind="search_opened", payload={"query": "q"}, created_at=t0 + timedelta(days=1)))
        for s in (10, 20, 30):
            db.add(UsageEvent(user_id=uid, kind="comparison_opened", payload={"query": "q"},
                              created_at=t0 + timedelta(days=1, seconds=s)))
        db.commit()
    assert client.get("/pilot", headers=h).json()["summary"]["app_measured_time_to_three"] == 30.0
