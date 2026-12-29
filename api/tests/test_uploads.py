import hashlib


def _session(client, h):
    return client.post("/sessions", headers=h, json={"label": "Nets", "recorded_on": "2026-12-28"}).json()["id"]


def _user(client, email):
    r = client.post("/auth/signup", json={"email": email, "name": "B", "password": "longenough1"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_upload_checksum_mismatch_is_rejected(client):
    h = _user(client, "upload1@example.com")
    sid = _session(client, h)
    data = b"not really a video"
    r = client.post(f"/sessions/{sid}/clips", headers=h, json={
        "title": "Drive", "sha256": hashlib.sha256(b"something else").hexdigest(), "size_bytes": len(data)})
    url = r.json()["upload_url"].replace("http://localhost:8000", "")
    assert client.put(url, content=data).status_code == 400


def test_duplicate_upload_returns_the_existing_clip_and_failed_job_is_reported(client, monkeypatch):
    from shotrecall_api import pose

    def broken(*_a, **_k):
        raise ValueError("could not open the video file")

    monkeypatch.setattr(pose, "extract", broken)
    monkeypatch.setattr(pose, "ensure_model", lambda d: d)
    monkeypatch.setattr(pose, "transcode", lambda s, d: False)

    h = _user(client, "upload2@example.com")
    sid = _session(client, h)
    data = b"\x00\x00\x00 ftypisom fake mp4 bytes"
    digest = hashlib.sha256(data).hexdigest()
    first = client.post(f"/sessions/{sid}/clips", headers=h, json={"title": "Pull", "sha256": digest, "size_bytes": len(data)}).json()
    url = first["upload_url"].replace("http://localhost:8000", "")
    clip = client.put(url, content=data).json()
    # Inline jobs retry with backoff, so the first attempt leaves it queued with the error recorded.
    assert clip["status"] in ("queued", "failed")

    again = client.post(f"/sessions/{sid}/clips", headers=h, json={"title": "Pull", "sha256": digest, "size_bytes": len(data)}).json()
    assert again["duplicate"] is True and again["clip"]["id"] == first["clip"]["id"]
    assert client.put(url, content=data).status_code == 409


def test_expired_or_forged_upload_url_is_refused(client):
    h = _user(client, "upload3@example.com")
    sid = _session(client, h)
    r = client.post(f"/sessions/{sid}/clips", headers=h, json={"title": "D", "sha256": "a" * 64, "size_bytes": 10}).json()
    url = r["upload_url"].replace("http://localhost:8000", "")
    forged = url.rsplit("sig=", 1)[0] + "sig=forged"
    assert client.put(forged, content=b"x").status_code == 403


def test_deleting_a_clip_removes_its_derived_data(client, monkeypatch):
    from shotrecall_api.seed import seed  # fresh demo so other tests are unaffected
    from shotrecall_api.storage import get_storage

    seed()
    body = client.post("/auth/demo").json()
    h = {"Authorization": f"Bearer {body['token']}"}
    q = body["featured_clip_id"]
    match = client.get(f"/clips/{q}/similar", headers=h).json()["results"][0]["clip"]["id"]
    cid = client.post("/comparisons", headers=h, json={"query_clip_id": q, "match_clip_id": match}).json()["id"]
    client.post("/feedback", headers=h, json={"query_clip_id": q, "match_clip_id": match, "label": "useful"})

    from shotrecall_api.db import SessionLocal
    from shotrecall_api.models import Clip

    with SessionLocal() as db:
        pose_key = db.get(Clip, match).pose_key
    assert get_storage().exists(pose_key)
    from shotrecall_api.config import get_settings

    monkeypatch.setattr(get_settings(), "demo_email", "not-the-demo@example.com")  # deletion is blocked on the demo
    assert client.delete(f"/clips/{match}", headers=h).status_code == 204
    assert not get_storage().exists(pose_key)
    assert client.get(f"/comparisons/{cid}", headers=h).status_code == 404


def test_clip_with_hidden_wrists_is_rejected_with_a_reason(client, monkeypatch):
    """Milestone 03: a missing pose must end as 'rejected' with advice, not as a crash."""
    import numpy as np
    from shotrecall_api import pose
    from shotrecall_ml import synthetic

    tracks, metas = synthetic.generate(seed=7, players=1, sessions=1)
    track = tracks[metas[0].clip_id].copy()
    track[:, [5, 6], 2] = 0.0  # both wrists never visible
    monkeypatch.setattr(pose, "extract", lambda *_a, **_k: (track, 30.0, 16 / 9, {"longest": 0.0, "total": 0.0}))
    monkeypatch.setattr(pose, "ensure_model", lambda d: d)
    monkeypatch.setattr(pose, "transcode", lambda s, d: False)

    h = _user(client, "upload4@example.com")
    sid = _session(client, h)
    data = b"pretend this is a side-on clip"
    r = client.post(f"/sessions/{sid}/clips", headers=h, json={
        "title": "Hidden", "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}).json()
    clip = client.put(r["upload_url"].replace("http://localhost:8000", ""), content=data).json()
    assert clip["status"] == "rejected"
    assert "wrist" in clip["error"] and "side-on" in clip["error"]
    assert np.isfinite(clip["quality"]["visibility"]["l_wrist"])
