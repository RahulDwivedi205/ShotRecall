"""Serverless hosting mode: files in the database, video uploads switched off."""

import numpy as np

from shotrecall_api.config import get_settings


def test_database_storage_round_trip(client):
    from shotrecall_api.storage import DatabaseStorage, load_pose, save_pose

    st = DatabaseStorage()
    track = np.random.default_rng(0).random((20, 13, 3)).astype(np.float32)
    save_pose(st, "poses/test/blob.npz", track, 30.0, 16 / 9)
    assert st.exists("poses/test/blob.npz")
    got, fps, aspect = load_pose(st, "poses/test/blob.npz")
    assert np.array_equal(got, track) and fps == 30.0
    st.delete("poses/test/blob.npz")
    assert not st.exists("poses/test/blob.npz")


def test_uploads_can_be_switched_off_with_a_clear_reason(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "video_uploads", False)
    r = client.post("/auth/signup", json={"email": "hosted@example.com", "name": "H", "password": "longenough1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    sid = client.post("/sessions", headers=h, json={"label": "Nets", "recorded_on": "2026-12-30"}).json()["id"]
    res = client.post(f"/sessions/{sid}/clips", headers=h, json={"title": "x", "sha256": "b" * 64, "size_bytes": 10})
    assert res.status_code == 503 and "Docker" in res.json()["detail"]
    assert client.get("/health").json()["video_uploads"] is False


def test_hosted_postgres_urls_get_the_psycopg_driver():
    from shotrecall_api.db import normalise_url

    assert normalise_url("postgres://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert normalise_url("postgresql://u@h/db").startswith("postgresql+psycopg://")
    assert normalise_url("sqlite:///x.db") == "sqlite:///x.db"


def test_search_works_with_poses_stored_in_the_database(client, monkeypatch):
    """Seed the demo into database storage and search it, as the hosted API does."""
    from shotrecall_api import index
    from shotrecall_api.seed import seed

    monkeypatch.setattr(get_settings(), "storage_backend", "database")
    seed()
    index._cache.clear()
    body = client.post("/auth/demo").json()
    h = {"Authorization": f"Bearer {body['token']}"}
    res = client.get(f"/clips/{body['featured_clip_id']}/similar", headers=h).json()["results"]
    assert len(res) == 5
    assert client.get(f"/clips/{res[0]['clip']['id']}/pose", headers=h).status_code == 200
    monkeypatch.setattr(get_settings(), "storage_backend", "local")
    seed()
    index._cache.clear()


def _browser_user(client, email="browser@example.com"):
    r = client.post("/auth/signup", json={"email": email, "name": "B", "password": "longenough1"})
    if r.status_code != 200:
        r = client.post("/auth/login", json={"email": email, "password": "longenough1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    sid = client.post("/sessions", headers=h, json={"label": "Nets", "recorded_on": "2026-12-30"}).json()["id"]
    return h, sid


def test_browser_upload_mode_indexes_the_pose_track_the_browser_sends(client, demo, monkeypatch):
    from shotrecall_api.security import check_signed

    monkeypatch.setattr(get_settings(), "upload_mode", "browser")
    track = client.get(f"/clips/{demo['featured']}/pose", headers=demo["headers"]).json()
    h, sid = _browser_user(client)

    r = client.post(f"/sessions/{sid}/clips", headers=h,
                    json={"title": "Phone drive", "sha256": "c" * 64, "size_bytes": 10_000, "filename": "drive.MOV"}).json()
    up = r["blob_upload"]
    assert r["upload_url"] is None and up["pathname"].endswith("/original.mov")
    assert check_signed(f"/blob/upload/{up['pathname']}", up["exp"], up["sig"], "upload")
    assert not check_signed(f"/blob/upload/{up['pathname']}x", up["exp"], up["sig"], "upload")

    cid = r["clip"]["id"]
    bad = client.post(f"/clips/{cid}/pose", headers=h, json={"fps": 30, "aspect": 1.7, "frames": [[[0, 0, 1]]] * 10})
    assert bad.status_code == 422

    clip = client.post(f"/clips/{cid}/pose", headers=h, json={
        "fps": track["fps"], "aspect": track["aspect"], "frames": track["frames"], "model": "mediapipe-web-1.5.0/lite"})
    body = clip.json()
    assert body["status"] == "ready", body
    assert body["video_url"].startswith(get_settings().web_origins[0] + "/media/blob/videos/")
    assert client.post(f"/clips/{cid}/pose", headers=h, json={
        "fps": 30, "aspect": 1.7, "frames": track["frames"]}).status_code == 409  # only once

    # it is searchable like any other clip
    assert client.get(f"/clips/{cid}/similar", headers=h).status_code == 200

    deleted = []
    monkeypatch.setattr("shotrecall_api.storage.delete_blob", deleted.append)
    assert client.delete(f"/clips/{cid}", headers=h).status_code == 204
    assert deleted == [f"blob/{up['pathname']}"]


def test_unusable_browser_poses_are_rejected_with_advice(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_mode", "browser")
    h, sid = _browser_user(client)
    r = client.post(f"/sessions/{sid}/clips", headers=h,
                    json={"title": "Nobody", "sha256": "d" * 64, "size_bytes": 10, "filename": "x.mp4"}).json()
    empty = [[[0.0, 0.0, 0.0]] * 13] * 60  # MediaPipe found nobody
    body = client.post(f"/clips/{r['clip']['id']}/pose", headers=h, json={"fps": 30, "aspect": 1.78, "frames": empty}).json()
    assert body["status"] == "rejected" and body["error"]


def test_precheck_explains_how_to_film_without_storing_anything(client, demo):
    track = client.get(f"/clips/{demo['featured']}/pose", headers=demo["headers"]).json()
    h, _ = _browser_user(client)
    good = client.post("/clips/precheck", headers=h, json={"fps": track["fps"], "aspect": track["aspect"],
                                                            "frames": track["frames"]}).json()
    assert good["usable"] and good["problems"] == [] and good["capture"]["detected"] > 0.9

    # the same swing, shrunk into the corner of a portrait frame
    small = [[[x * 0.25, y * 0.25, v] for x, y, v in f] for f in track["frames"]]
    bad = client.post("/clips/precheck", headers=h, json={"fps": 30, "aspect": 0.56, "frames": small}).json()
    codes = {a["code"] for a in bad["advice"]}
    assert "too_small" in codes and "portrait" not in codes  # real clips were portrait and fine


def test_indexing_stores_filming_advice_with_the_quality_report(client, demo):
    clip = client.get(f"/clips/{demo['featured']}", headers=demo["headers"]).json()
    assert "advice" in clip["quality"] and "capture" in clip["quality"]


def test_a_first_session_is_searched_within_itself_and_dropped_frames_are_flagged(client, demo, monkeypatch):
    """Real first uploads: one nets session, sent over WhatsApp (docs/real-clips.md)."""
    monkeypatch.setattr(get_settings(), "upload_mode", "browser")
    track = client.get(f"/clips/{demo['featured']}/pose", headers=demo["headers"]).json()
    h, sid = _browser_user(client, "first-session@example.com")
    pose = {"fps": track["fps"], "aspect": track["aspect"], "frames": track["frames"], "model": "mediapipe-web-1.5.0/lite"}

    ids = []
    for n, freeze in ((1, 0.0), (2, 0.6)):
        r = client.post(f"/sessions/{sid}/clips", headers=h, json={
            "title": f"Nets {n}", "sha256": str(n) * 64, "size_bytes": 10_000, "filename": "clip.mp4"}).json()
        body = client.post(f"/clips/{r['clip']['id']}/pose", headers=h,
                           json={**pose, "freeze_longest": freeze, "freeze_total": freeze}).json()
        assert body["status"] == "ready", body
        ids.append(body)

    assert "frozen" not in [a["code"] for a in ids[0]["quality"]["advice"]]
    assert "frozen" in [a["code"] for a in ids[1]["quality"]["advice"]]
    assert ids[1]["quality"]["capture"]["freeze"] == {"longest": 0.6, "total": 0.6}

    res = client.get(f"/clips/{ids[0]['id']}/similar", headers=h).json()
    assert res["scope"] == "same_session" and [x["clip"]["id"] for x in res["results"]] == [ids[1]["id"]]
    assert client.get(f"/clips/{demo['featured']}/similar", headers=demo["headers"]).json()["scope"] == "other_sessions"

    check = client.post(f"/clips/precheck?session_id={sid}", headers=h, json={**pose, "freeze_longest": 0.6}).json()
    assert "frozen" in [a["code"] for a in check["advice"]]
