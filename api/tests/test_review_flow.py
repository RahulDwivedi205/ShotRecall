def _comparison(client, demo):
    h, q = demo["headers"], demo["featured"]
    match = client.get(f"/clips/{q}/similar", headers=h).json()["results"][0]["clip"]["id"]
    cid = client.post("/comparisons", headers=h, json={"query_clip_id": q, "match_clip_id": match}).json()["id"]
    return cid, q, match


def test_comparison_has_monotone_alignment_and_plant_frames(client, demo):
    cid, q, _ = _comparison(client, demo)
    body = client.get(f"/comparisons/{cid}", headers=demo["headers"]).json()
    pairs = body["alignment"]
    assert len(pairs) > 10
    assert all(b[0] > a[0] and b[1] >= a[1] for a, b in zip(pairs, pairs[1:]))
    assert body["query"]["events"]["plant_frame"] is not None
    assert body["query"]["id"] == q


def test_notes_and_manual_sync_correction(client, demo):
    cid, q, _ = _comparison(client, demo)
    h = demo["headers"]
    assert client.patch(f"/comparisons/{cid}", headers=h, json={"sync_offset": 3}).json()["sync_offset"] == 3
    n = client.post(f"/comparisons/{cid}/notes", headers=h, json={"clip_id": q, "frame": 22, "body": "Head over the knee"})
    assert n.status_code == 200
    bad = client.post(f"/comparisons/{cid}/notes", headers=h, json={"clip_id": q, "frame": 9999, "body": "x"})
    assert bad.status_code == 422
    notes = client.get(f"/comparisons/{cid}", headers=h).json()["notes"]
    mine = [x for x in notes if x["mine"]]
    assert [x["body"] for x in mine] == ["Head over the knee"] and mine[0]["author"] == "Demo batter"
    assert all(x["author"] == "Coach Demo" for x in notes if not x["mine"])  # seeded coach notes


def test_review_link_is_read_only_skeleton_and_revocable(client, demo):
    cid, _, _ = _comparison(client, demo)
    h = demo["headers"]
    link = client.post(f"/comparisons/{cid}/links", headers=h, json={"days": 7}).json()
    token = link["url"].rsplit("/", 1)[-1]
    view = client.get(f"/review/{token}")
    assert view.status_code == 200
    body = view.json()
    assert body["read_only"] and body["query"]["video_url"] is None  # skeleton-only by default
    assert client.get(f"/review/{token}/pose/{body['query']['id']}").status_code == 200
    assert client.delete(f"/comparisons/{cid}/links/{link['id']}", headers=h).json()["revoked"]
    assert client.get(f"/review/{token}").status_code == 404


def test_expired_link_is_refused(client, demo):
    from datetime import timedelta

    from shotrecall_api.db import SessionLocal
    from shotrecall_api.models import ReviewLink, now

    cid, _, _ = _comparison(client, demo)
    link = client.post(f"/comparisons/{cid}/links", headers=demo["headers"], json={}).json()
    with SessionLocal() as db:
        row = db.get(ReviewLink, link["id"])
        row.expires_at = now() - timedelta(minutes=1)
        db.commit()
    assert client.get(f"/review/{link['url'].rsplit('/', 1)[-1]}").status_code == 410
