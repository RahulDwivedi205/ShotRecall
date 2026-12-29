"""Coaches and players: invite, consent, scoped access, and ending access."""

import pytest

from shotrecall_api.config import get_settings


def _account(client, email, role="player", name=None):
    r = client.post("/auth/signup", json={"email": email, "name": name or email.split("@")[0], "password": "longenough1",
                                          "role": role})
    if r.status_code == 409:
        r = client.post("/auth/login", json={"email": email, "password": "longenough1"})
    body = r.json()
    return {"Authorization": f"Bearer {body['token']}"}, body["user"]


@pytest.fixture()
def squad(client, demo):
    """A coach, and the demo batter's library copied into a fresh player's account via the demo pose tracks."""
    coach_h, coach = _account(client, "coach-a@example.com", "coach", "Coach A")
    player_h, player = _account(client, "player-a@example.com", "player", "Player A")
    other_h, _ = _account(client, "player-b@example.com", "player", "Player B")
    return {"coach": coach_h, "coach_user": coach, "player": player_h, "player_user": player, "other": other_h}


def _invite(client, h):
    inv = client.post("/coach/invites", headers=h, json={"days": 7}).json()
    return inv, inv["url"].rsplit("/", 1)[-1]


def test_only_coaches_make_invites_and_players_must_accept(client, squad):
    assert squad["coach_user"]["role"] == "coach" and squad["player_user"]["role"] == "player"
    assert client.post("/coach/invites", headers=squad["player"], json={}).status_code == 403
    inv, token = _invite(client, squad["coach"])
    assert client.get(f"/invites/{token}").json()["coach"] == "Coach A"  # readable before signing in

    sid = client.post("/sessions", headers=squad["player"], json={"label": "Nets", "recorded_on": "2026-12-30"}).json()["id"]
    pid = squad["player_user"]["id"]
    # no access before the player accepts
    assert client.get(f"/sessions?player={pid}", headers=squad["coach"]).status_code == 404
    assert client.get(f"/sessions/{sid}", headers=squad["coach"]).status_code == 404

    assert client.post(f"/invites/{token}/accept", headers=squad["player"]).json()["coach"] == "Coach A"
    assert client.post(f"/invites/{token}/accept", headers=squad["player"]).json()["already"] is True
    assert client.post(f"/invites/{token}/accept", headers=squad["coach"]).status_code == 422  # own link
    players = client.get("/coach/players", headers=squad["coach"]).json()
    assert [p["name"] for p in players] == ["Player A"] and players[0]["sessions"] == 1
    assert client.get(f"/sessions?player={pid}", headers=squad["coach"]).json()[0]["id"] == sid
    # a coach can add a session for the player; it belongs to the player
    made = client.post("/sessions", headers=squad["coach"], json={"label": "Coach nets", "recorded_on": "2026-12-30",
                                                                 "player_id": pid}).json()
    assert {s["id"] for s in client.get("/sessions", headers=squad["player"]).json()} == {sid, made["id"]}
    # but not for someone who never accepted
    other = client.get("/auth/me", headers=squad["other"]).json()["id"]
    assert client.post("/sessions", headers=squad["coach"], json={"label": "x", "recorded_on": "2026-12-30",
                                                                 "player_id": other}).status_code == 404

    # the player ends it; access stops at once, and the invite can be withdrawn
    assert client.get("/me/coaches", headers=squad["player"]).json()[0]["name"] == "Coach A"
    assert client.delete(f"/me/coaches/{squad['coach_user']['id']}", headers=squad["player"]).status_code == 204
    assert client.get(f"/sessions/{sid}", headers=squad["coach"]).status_code == 404
    client.delete(f"/coach/invites/{inv['id']}", headers=squad["coach"])
    assert client.get(f"/invites/{token}").status_code == 404


def test_coach_searches_compares_and_notes_but_cannot_delete_or_share(client, demo):
    """The seeded demo coach coaches the demo batter."""
    coach = client.post("/auth/demo?role=coach").json()
    ch = {"Authorization": f"Bearer {coach['token']}"}
    assert coach["user"]["role"] == "coach" and coach["user"]["demo"]
    players = client.get("/coach/players", headers=ch).json()
    assert [p["name"] for p in players] == ["Demo batter"] and players[0]["ready"] == 36

    q = demo["featured"]
    res = client.get(f"/clips/{q}/similar", headers=ch).json()["results"]
    assert res == client.get(f"/clips/{q}/similar", headers=demo["headers"]).json()["results"]  # the batter's ranking
    m = res[0]["clip"]["id"]
    cid = client.post("/comparisons", headers=ch, json={"query_clip_id": q, "match_clip_id": m}).json()["id"]
    # the same comparison the batter opens: one shared place for notes
    assert client.post("/comparisons", headers=demo["headers"], json={"query_clip_id": q, "match_clip_id": m}).json()["id"] == cid
    note = client.post(f"/comparisons/{cid}/notes", headers=ch, json={"clip_id": q, "frame": 3, "body": "Watch the head"}).json()
    assert note["author"] == "Coach Demo" and note["mine"]

    feed = client.get("/me/notes", headers=demo["headers"]).json()
    assert feed[0]["body"] == "Watch the head" and feed[0]["author"] == "Coach Demo"
    view = client.get(f"/comparisons/{cid}", headers=demo["headers"]).json()
    assert view["is_owner"] and not [n for n in view["notes"] if n["mine"] and n["body"] == "Watch the head"]

    assert client.delete(f"/clips/{m}", headers=ch).status_code == 403  # demo
    assert client.post(f"/comparisons/{cid}/links", headers=ch, json={}).status_code == 404  # only the batter shares
    assert client.post("/coach/invites", headers=ch, json={}).status_code == 403  # shared demo coach
    # the batter may delete the coach's note on their comparison
    assert client.delete(f"/comparisons/{cid}/notes/{note['id']}", headers=demo["headers"]).status_code == 204


def test_coach_uploads_into_a_players_library(client, demo, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_mode", "browser")
    track = client.get(f"/clips/{demo['featured']}/pose", headers=demo["headers"]).json()
    coach_h, _ = _account(client, "coach-up@example.com", "coach", "Coach Up")
    player_h, player = _account(client, "player-up@example.com")
    _, token = _invite(client, coach_h)
    client.post(f"/invites/{token}/accept", headers=player_h)
    sid = client.post("/sessions", headers=coach_h, json={"label": "Filmed by coach", "recorded_on": "2026-12-30",
                                                         "player_id": player["id"]}).json()["id"]
    pre = client.post(f"/clips/precheck?session_id={sid}", headers=coach_h,
                      json={"fps": track["fps"], "aspect": track["aspect"], "frames": track["frames"]}).json()
    assert pre["usable"]
    r = client.post(f"/sessions/{sid}/clips", headers=coach_h,
                    json={"title": "Drive", "sha256": "f" * 64, "size_bytes": 100, "filename": "d.mp4"}).json()
    assert f"videos/{player['id']}/" in r["blob_upload"]["pathname"]  # stored under the player
    done = client.post(f"/clips/{r['clip']['id']}/pose", headers=coach_h, json={
        "fps": track["fps"], "aspect": track["aspect"], "frames": track["frames"]}).json()
    assert done["status"] == "ready" and done["owner_id"] == player["id"]
    assert [c["id"] for c in client.get("/clips", headers=player_h).json()] == [done["id"]]
    assert client.delete(f"/clips/{done['id']}", headers=coach_h).status_code == 404  # only the player deletes
