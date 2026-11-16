from datetime import date, datetime, timedelta, timezone

import pytest

from boredroom import memos, reads, reminders, timeoff
from boredroom.models import Board, DayOff, Memo, Person, PushLog, PushSubscription

from .conftest import NOW
from .test_review import KRILLION

IST = timezone(timedelta(hours=5, minutes=30))


def test_tenure_steps_over_a_day_off():
    d = date(2026, 10, 30)
    days = {d - timedelta(days=k) for k in (1, 3, 4)}  # filed 29, 27, 26; missed 28
    assert reads.tenure(days, d) == (1, 2, True)
    assert reads.tenure(days, d, 1, {d - timedelta(days=2)}) == (3, 3, True)  # the 28th off: not counted, not ended
    assert reads.tenure(days - {d - timedelta(days=1)}, d, 1, {d - timedelta(days=1)}) == (0, 2, False)  # the 28th still breaks it


def test_paid_time_off_comes_a_day_a_month_and_banks_up_to_three(db, person):
    p = person("ivan")
    p.created_at = datetime(2026, 6, 20, tzinfo=timezone.utc)
    db.commit()
    assert timeoff.banked(db, p, NOW) == 3  # june to october is five months, but the bank holds three
    db.add(DayOff(person_id=p.id, day=date(2026, 10, 2), kind="pto"))
    db.add(DayOff(person_id=p.id, day=date(2026, 10, 9), kind="comp_off"))  # free
    db.commit()
    assert timeoff.banked(db, p, NOW) == 2
    assert timeoff.banked(db, p, datetime(2026, 12, 2, 6, tzinfo=timezone.utc)) == 3
    p.created_at = NOW
    db.query(DayOff).delete()
    db.commit()
    assert timeoff.banked(db, p, NOW) == 1  # someone new has their first day at once


@pytest.fixture
def ivan(db, seat, app):
    app.config["CLOCK"] = lambda: NOW
    a = seat("ivan")
    a.code = a.post("/boards", {"name": "soup"}).json["invite"]["code"]
    a.put("/boards/soup/agenda/krillion")
    p = db.query(Person).filter_by(username="ivan").one()
    n = reads.REGISTRY["krillion"].current(NOW, p.tz)
    return a, p, n


def test_paid_time_off_keeps_yesterdays_lapse(db, ivan):
    a, p, n = ivan
    for back in (2, 3, 4):  # three days, then missed yesterday
        a.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    today = reads.game_day("krillion", p, NOW)
    yesterday = today - timedelta(days=1)
    r = a.get("/boards/soup/today").json
    assert r["items"][0]["tenure"] == {"days": 0, "at_risk": False}
    assert r["time_off"]["banked"] == 1
    (offer,) = r["time_off"]["offers"]
    assert offer == {"day": yesterday.isoformat(), "kind": "pto", "note": "",
                     "saves": [{"game": "krillion", "name": "krillion", "tenure": 3}]}

    r = a.post("/boards/soup/time-off", {"day": yesterday.isoformat()})
    assert r.status_code == 200, r.json
    assert r.json["items"][0]["tenure"] == {"days": 3, "at_risk": True}  # alive again, and today still to play
    assert r.json["time_off"]["offers"] == [] and r.json["time_off"]["banked"] == 0
    assert r.json["time_off"]["taken"] == [{"day": yesterday.isoformat(), "kind": "pto"}]
    assert a.post("/boards/soup/time-off", {"day": yesterday.isoformat()}).status_code == 409

    a.post("/pastes", {"text": KRILLION.format(n=n, score=300)})
    assert a.get("/boards/soup/today").json["items"][0]["tenure"] == {"days": 4, "at_risk": False}
    assert a.get("/boards/soup/members/ivan").json["time_off"] == [{"day": yesterday.isoformat(), "kind": "pto"}]


def test_time_off_only_when_it_saves_something(db, ivan):
    a, p, n = ivan
    today = reads.game_day("krillion", p, NOW)
    a.post("/pastes", {"text": KRILLION.format(n=n - 1, score=300)})
    assert a.get("/boards/soup/today").json["time_off"]["offers"] == []  # nothing lapsed
    r = a.post("/boards/soup/time-off", {"day": (today - timedelta(days=1)).isoformat()})
    assert r.status_code == 409 and "nothing to keep" in r.json["error"]
    a.post("/pastes", {"text": KRILLION.format(n=n - 3, score=300)})
    r = a.post("/boards/soup/time-off", {"day": (today - timedelta(days=2)).isoformat()})
    assert r.status_code == 409 and "yesterday only" in r.json["error"]
    assert a.post("/boards/soup/time-off", {"day": "soon"}).status_code == 400


def test_an_empty_bank_still_shows_the_lapse_but_cant_take_it(db, ivan):
    a, p, n = ivan
    db.add(DayOff(person_id=p.id, day=date(2026, 10, 3), kind="pto"))
    db.commit()
    a.post("/pastes", {"text": KRILLION.format(n=n - 2, score=300)})
    r = a.get("/boards/soup/today").json["time_off"]
    assert r["banked"] == 0 and len(r["offers"]) == 1
    r = a.post("/boards/soup/time-off", {"day": r["offers"][0]["day"]})
    assert r.status_code == 409 and "in the bank" in r.json["error"]


def test_a_closed_day_is_a_comp_off(db, ivan):
    """boredroom was down: the closed day is free, and open for a week, not just yesterday."""
    a, p, n = ivan
    today = reads.game_day("krillion", p, NOW)
    shut = today - timedelta(days=3)
    for back in (1, 2, 4, 5):  # missed only the day it was down
        a.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    db.add(DayOff(person_id=p.id, day=date(2026, 10, 3), kind="pto"))  # nothing in the bank
    timeoff.close(db, shut)
    db.commit()
    (offer,) = a.get("/boards/soup/today").json["time_off"]["offers"]
    assert (offer["day"], offer["kind"], offer["note"]) == (shut.isoformat(), "comp_off", "boredroom was down")
    assert offer["saves"][0]["tenure"] == 4
    r = a.post("/boards/soup/time-off", {"day": shut.isoformat()})
    assert r.status_code == 200, r.json
    assert r.json["items"][0]["tenure"] == {"days": 4, "at_risk": True}
    assert r.json["time_off"]["taken"][0] == {"day": shut.isoformat(), "kind": "comp_off"}


def test_the_chair_closes_the_boards_office(db, ivan, seat):
    a, p, n = ivan
    judy = seat("judy")
    judy.post("/boards/join", {"code": a.code})
    judy.put("/boards/soup/agenda/krillion")
    for back in (1, 3):
        judy.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    shut = reads.game_day("krillion", p, NOW) - timedelta(days=2)
    assert judy.put(f"/boards/soup/closures/{shut}").status_code == 403
    assert a.put(f"/boards/soup/closures/{shut - timedelta(days=9)}").status_code == 400
    r = a.put(f"/boards/soup/closures/{shut}")
    assert r.json["closures"] == [{"day": shut.isoformat(), "board": True, "note": "ivan closed the soup office"}]
    (offer,) = judy.get("/boards/soup/today").json["time_off"]["offers"]
    assert (offer["kind"], offer["note"]) == ("comp_off", "ivan closed the soup office")
    assert a.delete(f"/boards/soup/closures/{shut}").json["closures"] == []
    assert judy.get("/boards/soup/today").json["time_off"]["offers"] == []


def test_the_meeting_takes_back_the_ending_and_notes_the_day_off(db, ivan):
    a, p, n = ivan
    for back in range(2, 10):  # eight days, then missed yesterday: a memo says it ended
        a.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    board = db.query(Board).one()
    memos.refresh(db, board, p, NOW)
    db.commit()
    assert db.query(Memo).filter_by(kind="ended").count() == 1
    yesterday = reads.game_day("krillion", p, NOW) - timedelta(days=1)
    assert a.post("/boards/soup/time-off", {"day": yesterday.isoformat()}).status_code == 200
    db.expire_all()
    memos.refresh(db, board, p, NOW)
    db.commit()
    assert db.query(Memo).filter_by(kind="ended").count() == 0  # gone, and not said again
    (m,) = db.query(Memo).filter_by(kind="timeoff").all()
    when = f"{yesterday:%a} {yesterday.day} {yesterday:%b}".lower()
    assert memos.text(m, {p.id: "ivan"}, None) == f"ivan took {when} as paid time off. ivan's 8-day krillion tenure carries on. hr has it on file."


def test_kinds_of_push_switch_off(ivan):
    a, p, n = ivan
    assert a.get("/me").json["push_off"] == []
    assert a.patch("/me", {"push_off": ["lapse", "lapse"]}).json["push_off"] == ["lapse"]
    assert a.patch("/me", {"push_off": ["digest-ish"]}).status_code == 400


def test_a_morning_push_offers_time_off_for_a_lapse(db, ivan, monkeypatch):
    """At nine your time; here eleven, as krillion's day turns at 09:30 IST."""
    monkeypatch.setattr(reminders, "LAPSE_AT", 11)
    a, p, n = ivan
    for back in (2, 3, 4):
        a.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    db.add(PushSubscription(person_id=p.id, endpoint="https://fcm.googleapis.com/fcm/send/x", p256dh="k", auth="a"))
    db.commit()
    nine = datetime(NOW.year, NOW.month, NOW.day, 11, 5, tzinfo=IST)
    assert list(reminders.lapses(db, nine - timedelta(hours=1))) == []  # nine o'clock only
    ((pid, keys, push),) = list(reminders.lapses(db, nine))
    assert pid == p.id and push.title == "your 3-day krillion tenure lapsed yesterday"
    assert push.body == "take yesterday as paid time off and it carries on. 1 day in the bank."
    assert list(reminders.lapses(db, nine + timedelta(minutes=30))) == []  # once a day
    p.push_off = ["lapse"]
    db.query(PushLog).delete()
    db.commit()
    assert list(reminders.lapses(db, nine)) == []  # switched off
