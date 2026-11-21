from dataclasses import replace
from datetime import datetime, timezone

import pytest

from boredroom import ops, reads

from .test_review import KRILLION

TOKEN = "a-test-ops-token"
KEYS = {"release", "people", "active", "results", "boards", "memos", "time_off", "push",
        "feedback", "game_requests", "throttle", "tenure"}


@pytest.fixture
def operator(app, client):
    app.config["BOREDROOM"] = replace(app.config["BOREDROOM"], ops_token=TOKEN)
    ops._cache.clear()
    h = {"Authorization": f"Bearer {TOKEN}"}
    return (lambda: client.get("/api/v1/ops", headers=h), lambda fid, b: client.post(f"/api/v1/ops/feedback/{fid}", headers=h, json=b), client)


def test_without_a_token_set_there_is_no_console(client):
    assert client.get("/api/v1/ops", headers={"Authorization": "Bearer anything"}).status_code == 404


def test_the_console_needs_its_token(client, operator):
    r = client.get("/api/v1/ops", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401 and r.json["ok"] is False
    assert client.post("/api/v1/ops/feedback/1", json={"seen": True}).status_code == 401
    r = operator[0]()
    assert r.status_code == 200 and set(r.json) == KEYS
    assert r.json["tenure"] == {"game": None, "days": 0} and r.json["results"]["best_day_7d"] is None


def test_the_console_counts_and_marks_notes(db, seat, operator):
    get, mark, _ = operator
    a, b = seat("trent"), seat("judy")
    code = a.post("/boards", {"name": "soup"}).json["invite"]["code"]
    b.post("/boards/join", {"code": code})
    n = reads.REGISTRY["krillion"].current(datetime.now(timezone.utc), "Asia/Kolkata")
    a.post("/pastes", {"text": KRILLION.format(n=n, score=300)})
    a.post("/pastes", {"text": KRILLION.format(n=n - 1, score=250)})
    b.post("/pastes", {"text": KRILLION.format(n=n, score=280)})
    assert b.post("/feedback", {"kind": "bug", "text": "the agenda jumps", "board": "soup"}).status_code == 201

    o = get().json
    assert o["people"]["guest"] == 2 and o["active"]["d7"] == 2 and o["boards"] == {"count": 1, "busiest_7d": {"slug": "soup", "results": 3}}
    r = o["results"]
    assert (r["d7"], r["all"], r["top_games_7d"], r["sources_7d"]) == (3, 3, [{"game": "krillion", "plays": 3}], {"share": 0, "extension": 0, "typed": 3})
    assert sum(r["by_hour"]) == r["today"] and len(r["by_hour"]) == 24
    assert o["tenure"] == {"game": "krillion", "days": 2}
    (f,) = o["feedback"]["items"]
    assert o["feedback"]["open"] == 1 and (f["username"], f["status"], f["seen"], f["replied"]) == ("judy", "open", False, False)

    r = mark(f["id"], {"seen": True})
    assert r.json["ok"] and r.json["item"]["seen"] is True
    r = mark(f["id"], {"status": "spam"})
    assert r.json["item"]["status"] == "spam" and get().json["feedback"]["open"] == 0
    assert mark(f["id"], {"status": "gone"}).status_code == 400
    assert mark(f["id"], {}).json["ok"] is False
    assert mark(999, {"seen": True}).status_code == 404


def test_top_games_for_today_the_week_and_all_time(seat, operator):
    a = seat("olivia")
    n = reads.REGISTRY["krillion"].current(datetime.now(timezone.utc), "Asia/Kolkata")
    a.post("/pastes", {"text": KRILLION.format(n=n, score=100)})
    r = operator[0]().json["results"]
    assert r["top_games"] == {w: [{"game": "krillion", "plays": 1}] for w in ("today", "d7", "all")}
    assert r["top_games_7d"] == r["top_games"]["d7"]


def test_game_requests_and_notes_are_worklists(db, seat, person, operator):
    from boredroom.models import Feedback, GameRequest
    get, mark, _ = operator
    p = person("rupert")
    for k in range(3):
        db.add(GameRequest(person_id=p.id, name=f"game {k}", raw="..."))
        db.add(Feedback(person_id=p.id, kind="idea", text=f"note {k}", release="2026-11-16"))
    db.commit()
    rq = get().json["game_requests"]
    assert rq["open"] == 3 and [(x["game"], x["username"], x["status"]) for x in rq["items"]][0] == ("game 2", "rupert", "open")

    ids = [x["id"] for x in rq["items"]]
    h, c = {"Authorization": f"Bearer {TOKEN}"}, operator[2]
    r = c.post(f"/api/v1/ops/game-requests/{ids[0]}", headers=h, json={"status": "done"})
    assert r.json == {"ok": True, "item": {**rq["items"][0], "status": "done"}}
    assert c.post(f"/api/v1/ops/game-requests/{ids[1]}", headers=h, json={"status": "spam"}).json["ok"]
    assert c.post(f"/api/v1/ops/game-requests/{ids[2]}", headers=h, json={"status": "nope"}).status_code == 400
    assert c.post("/api/v1/ops/game-requests/999", headers=h, json={"status": "done"}).status_code == 404
    rq = get().json["game_requests"]
    assert rq["open"] == 1 and [x["status"] for x in rq["items"]] == ["open", "done"]  # open first, then done; spam out

    fb = get().json["feedback"]["items"]
    mark(fb[0]["id"], {"status": "done"})
    mark(fb[1]["id"], {"status": "spam"})
    assert [x["status"] for x in get().json["feedback"]["items"]] == ["open", "done"]


def test_the_console_tells_the_extension_from_a_share(seat, operator):
    a = seat("peggy")
    n = reads.REGISTRY["krillion"].current(datetime.now(timezone.utc), "Asia/Kolkata")
    for k, source in enumerate(("extension", "share", "import", None)):  # "import" is internal: a typed paste
        a.post("/pastes", {"text": KRILLION.format(n=n - k, score=100), **({"source": source} if source else {})})
    assert operator[0]().json["results"]["sources_7d"] == {"share": 1, "extension": 1, "typed": 2}
