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
