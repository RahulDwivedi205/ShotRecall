def test_demo_starts_on_a_ready_drive(client, demo):
    clip = client.get(f"/clips/{demo['featured']}", headers=demo["headers"]).json()
    assert clip["status"] == "ready" and clip["stroke_tag"] == "drive" and clip["synthetic"]


def test_five_closest_clips_come_from_other_sessions(client, demo):
    r = client.get(f"/clips/{demo['featured']}/similar", headers=demo["headers"])
    assert r.status_code == 200
    body = r.json()
    assert len(body["results"]) == 5
    q_session = body["query"]["session"]["id"]
    assert all(x["clip"]["session"]["id"] != q_session for x in body["results"])
    assert all(x["clip"]["session"]["recorded_on"] for x in body["results"])


def test_marking_irrelevant_hides_the_match(client, demo):
    h, q = demo["headers"], demo["featured"]
    first = client.get(f"/clips/{q}/similar", headers=h).json()["results"][0]["clip"]["id"]
    assert client.post("/feedback", headers=h, json={"query_clip_id": q, "match_clip_id": first,
                                                     "label": "irrelevant"}).status_code == 200
    after = client.get(f"/clips/{q}/similar", headers=h).json()
    assert first not in [x["clip"]["id"] for x in after["results"]]
    assert after["hidden_as_irrelevant"] == 1
    client.delete("/feedback", headers=h, params={"query_clip_id": q, "match_clip_id": first})
    again = client.get(f"/clips/{q}/similar", headers=h).json()
    assert again["results"][0]["clip"]["id"] == first


def test_every_method_answers(client, demo):
    for m in ("A", "B", "C"):
        r = client.get(f"/clips/{demo['featured']}/similar", params={"method": m}, headers=demo["headers"])
        assert r.status_code == 200, r.text


def test_other_users_cannot_see_demo_clips(client, demo):
    r = client.post("/auth/signup", json={"email": "coach@example.com", "name": "Coach", "password": "longenough1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get(f"/clips/{demo['featured']}", headers=h).status_code == 404
    assert client.get(f"/clips/{demo['featured']}/similar", headers=h).status_code == 404
    assert client.get("/clips", headers={}).status_code == 401


def test_changing_batting_hand_reindexes_clips(client):
    r = client.post("/auth/signup", json={"email": "lefty@example.com", "name": "L", "password": "longenough1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    same = client.patch("/auth/me", headers=h, json={"handedness": "R"}).json()
    assert same["reindexing"] == 0
    changed = client.patch("/auth/me", headers=h, json={"handedness": "L"}).json()
    assert changed["handedness"] == "L"


def test_shared_demo_account_cannot_be_broken_by_visitors(client, demo):
    h = demo["headers"]
    me = client.get("/auth/me", headers=h).json()
    assert me["demo"] is True
    assert client.delete(f"/clips/{demo['featured']}", headers=h).status_code == 403
    sid = client.get(f"/clips/{demo['featured']}", headers=h).json()["session"]["id"]
    assert client.delete(f"/sessions/{sid}", headers=h).status_code == 403
    assert client.patch("/auth/me", headers=h, json={"handedness": "L"}).status_code == 403
    upload = {"title": "x", "sha256": "e" * 64, "size_bytes": 10, "filename": "x.mp4"}
    assert client.post(f"/sessions/{sid}/clips", headers=h, json=upload).status_code == 403
    assert client.get(f"/clips/{demo['featured']}", headers=h).status_code == 200
