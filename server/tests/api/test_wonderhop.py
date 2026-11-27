"""Wonderhop's parts are games of their own; the whole (out of 2,800) follows them."""
from boredroom import filing, reads, reminders
from boredroom.models import Agenda, Board, BoardGame, Person, Result
from boredroom.parser import REGISTRY

from .conftest import NOW

N = REGISTRY["wonderhop_sky"].current(NOW, "Asia/Kolkata")
DAY = (f"Wonderhop #{N} · 1780/2800\n☁️ ⭐⭐⭐🟧⭐🟧🟥 470\n🌊 ⭐🟧🟥🟧⭐🟩⭐ 450\n⏳ ⭐🟨🟨🟩⭐⭐⬜ 500\n"
       f"🔮 🟨🟩⬜🟨⭐⬜🟨 360\nRarest answer: 0.01% 🤯\nhttps://wonderhop.io/?defi={N}C470A450P500F360")
HALF = (f"Wonderhop #{N} · 1270/2800\n☁️ ⭐⭐⭐⭐⭐⭐⭐ 700\n🌊 🟩🟩⭐🟧⭐🟩⭐ 570\n⏳ ⬜⬜⬜⬜⬜⬜⬜ 😢\n"
        f"🔮 ⬜⬜⬜⬜⬜⬜⬜ 😢\nhttps://wonderhop.io/?defi={N}C700A570")
SKY = f"Wonderhop #{N} · ☁️ Sky 700/700\n⭐⭐⭐⭐⭐⭐⭐\n🏆 1st/29,660\nhttps://wonderhop.io/?defi={N}C700"
PAST = f"Wonderhop #{N} · ⏳ Past {{}}/700\n⭐🟨🟨🟩⭐⭐⬜\nhttps://wonderhop.io/?defi={N}P{{}}"
FUTURE = f"Wonderhop #{N} · 🔮 Future 300/700\n🟨🟩⬜🟨⭐⬜🟨\nhttps://wonderhop.io/?defi={N}F300"


def whole(db, p):
    return db.query(Result).filter_by(person_id=p.id, game_id="wonderhop").one_or_none()


def test_full_card_files_four_parts_and_the_whole(db, person):
    p = person("ivan")
    f = filing.file_paste(db, p, DAY, now=NOW)
    assert [e.game for e in f.events] == ["wonderhop_sky", "wonderhop_abyss", "wonderhop_past", "wonderhop_future", "wonderhop"]
    w = whole(db, p)
    assert w.metrics == {"score": 1780} and w.raw == DAY and w.puzzle_key == str(N)
    assert {f["name"]: f["value"] for f in w.fields if f["visibility"] == "public"} == {
        "parts": "sky 470 · abyss 450 · past 500 · future 360"}


def test_part_way_has_no_whole_until_the_last_part(db, person):
    p = person("ivan")
    f = filing.file_paste(db, p, HALF, now=NOW)
    assert [e.game for e in f.events] == ["wonderhop_sky", "wonderhop_abyss"] and whole(db, p) is None
    filing.file_paste(db, p, PAST.format(500, 500), now=NOW)
    assert whole(db, p) is None
    last = filing.file_paste(db, p, FUTURE, now=NOW)
    assert [e.game for e in last.events] == ["wonderhop_future", "wonderhop"]
    assert whole(db, p).metrics == {"score": 2070}
    # the card again, after all four: duplicates, and the whole isn't touched
    assert [e.kind for e in filing.file_paste(db, p, HALF, now=NOW).events] == ["duplicate", "duplicate"]


def test_single_then_day_card_merges(db, person):
    p = person("ivan")
    filing.file_paste(db, p, SKY, now=NOW)
    f = filing.file_paste(db, p, HALF, now=NOW)
    assert [(e.game, e.kind) for e in f.events] == [("wonderhop_sky", "duplicate"), ("wonderhop_abyss", "filed")]


def test_amending_a_part_amends_the_whole_and_withdrawing_withdraws_it(db, person):
    p = person("ivan")
    filing.file_paste(db, p, HALF, now=NOW)
    filing.file_paste(db, p, FUTURE, now=NOW)
    first = filing.file_paste(db, p, PAST.format(500, 500), now=NOW)
    again = filing.file_paste(db, p, PAST.format(600, 600), now=NOW)
    assert again.events[0].kind == "conflict"
    filing.replace(db, p, first.events[0].result_id, again.paste_id, now=NOW)
    w = whole(db, p)
    assert w.metrics == {"score": 2170} and w.amended_at is not None
    filing.withdraw(db, p, first.events[0].result_id, now=NOW)
    assert whole(db, p).withdrawn_at is not None
    back = filing.file_paste(db, p, PAST.format(550, 550), now=NOW)
    assert [e.game for e in back.events] == ["wonderhop_past", "wonderhop"]
    assert whole(db, p).withdrawn_at is None and whole(db, p).metrics == {"score": 2120}


def test_the_whole_cant_be_withdrawn_itself(db, person):
    import pytest
    from werkzeug.exceptions import HTTPException
    p = person("ivan")
    filing.file_paste(db, p, DAY, now=NOW)
    with pytest.raises(HTTPException):
        filing.withdraw(db, p, whole(db, p).id, now=NOW)


def _board(db, seat):
    a, b, c = seat("ivan"), seat("judy"), seat("dev")
    code = a.post("/boards", {"name": "soup"}).json["invite"]["code"]
    for x in (b, c):
        x.post("/boards/join", {"code": code})
    for x in (a, b, c):
        x.put("/boards/soup/agenda/wonderhop_sky")  # any part puts the whole family on
    return a, b, c


def test_a_family_goes_on_and_off_together_and_shows_once(db, seat):
    a, b, c = _board(db, seat)
    board = db.query(Board).one()
    ivan = db.query(Person).filter_by(username="ivan").one()
    on = {x.game_id for x in db.query(Agenda).filter_by(board_id=board.id, person_id=ivan.id)}
    assert on == {"wonderhop", "wonderhop_sky", "wonderhop_abyss", "wonderhop_past", "wonderhop_future"}
    j = a.get("/boards/soup").json
    assert [g["game"] for g in j["library"]] == ["wonderhop"] and j["you"]["agenda"] == ["wonderhop"]
    a.delete("/boards/soup/agenda/wonderhop")
    assert not db.query(Agenda).filter_by(board_id=board.id, person_id=ivan.id).count()
    a.delete("/boards/soup/library/wonderhop")
    assert not db.query(BoardGame).filter_by(board_id=board.id).count()


def test_today_nests_parts_and_minutes_rank_full_days_only(db, seat):
    _board(db, seat)
    board = db.query(Board).one()
    ivan, judy, dev = (db.query(Person).filter_by(username=n).one() for n in ("ivan", "judy", "dev"))
    filing.file_paste(db, ivan, DAY, now=NOW)
    filing.file_paste(db, judy, HALF, now=NOW)
    db.commit()

    t = reads.today(db, board, judy, now=NOW)
    [row] = t["items"]
    assert row["game"] == "wonderhop" and row["filed"] and row["so_far"] == 1270 and row["mine"] is None
    assert [(x["game"], x["filed"], x["place"]) for x in row["parts"]] == [
        ("wonderhop_sky", True, "1"), ("wonderhop_abyss", True, "1"), ("wonderhop_past", False, ""), ("wonderhop_future", False, "")]
    assert not reads.today(db, board, dev, now=NOW)["items"][0]["filed"]

    m = reads.minutes(db, board, dev, "wonderhop", None, now=NOW)
    [top] = m["rows"]
    assert (top["nickname"], top["place"], top["metrics"]) == ("ivan", "1", {"score": 1780})
    assert {"name": "placings", "value": "2·2·1·1", "visibility": "public"} in top["fields"]
    assert m["partway"] == [{"nickname": "judy", "parts": ["wonderhop_sky", "wonderhop_abyss"], "score": 1270}]
    assert m["not_in"] == ["dev"] and [p["game"] for p in m["parts"]] == list(REGISTRY["wonderhop"].parts)


def test_nudges_count_any_part_as_filed(db, person):
    p = person("ivan")
    day = reads.game_day("wonderhop", p, NOW)
    assert not reminders._filed(db, p.id, "wonderhop", day)
    filing.file_paste(db, p, HALF, now=NOW)
    assert reminders._filed(db, p.id, "wonderhop", day)
