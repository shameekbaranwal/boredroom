from datetime import date, timedelta

import pytest

from boredroom import reads, timeoff
from boredroom.models import Board, DayOff, Memo, Person

from .conftest import NOW
from .test_review import KRILLION


def test_tenure_steps_over_a_day_off():
    d = date(2026, 10, 30)
    days = {d - timedelta(days=k) for k in (1, 3, 4)}  # filed 29, 27, 26; missed 28
    assert reads.tenure(days, d) == (1, 2, True)
    assert reads.tenure(days, d, 1, {d - timedelta(days=2)}) == (3, 3, True)  # the 28th off: not counted, not ended
    assert reads.tenure(days - {d - timedelta(days=1)}, d, 1, {d - timedelta(days=1)}) == (0, 2, False)  # yesterday off, but the 28th still breaks it


@pytest.fixture
def ivan(db, seat, app):
    app.config["CLOCK"] = lambda: NOW
    a = seat("ivan")
    a.post("/boards", {"name": "soup"})
    a.put("/boards/soup/agenda/krillion")
    p = db.query(Person).filter_by(username="ivan").one()
    n = reads.REGISTRY["krillion"].current(NOW, p.tz)
    return a, p, n


def test_a_day_off_keeps_yesterdays_lapse(db, ivan):
    a, p, n = ivan
    for back in (2, 3, 4):  # three days, then missed yesterday
        a.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    today = reads.game_day("krillion", p, NOW)
    yesterday = today - timedelta(days=1)
    r = a.get("/boards/soup/today").json
    assert r["items"][0]["tenure"] == {"days": 0, "at_risk": False}
    (offer,) = r["time_off"]["offers"]
    assert offer == {"day": yesterday.isoformat(), "kind": "leave", "note": "", "left": 2,
                     "saves": [{"game": "krillion", "name": "krillion", "tenure": 3}]}

    r = a.post("/boards/soup/time-off", {"day": yesterday.isoformat()})
    assert r.status_code == 200, r.json
    assert r.json["items"][0]["tenure"] == {"days": 3, "at_risk": True}  # alive again, and today still to play
    assert r.json["time_off"]["offers"] == [] and r.json["time_off"]["left"] == timeoff.PER_MONTH - (
        1 if yesterday.month == today.month else 0)
    assert r.json["time_off"]["taken"] == [{"day": yesterday.isoformat(), "kind": "leave"}]
    assert a.post("/boards/soup/time-off", {"day": yesterday.isoformat()}).status_code == 409

    a.post("/pastes", {"text": KRILLION.format(n=n, score=300)})
    assert a.get("/boards/soup/today").json["items"][0]["tenure"] == {"days": 4, "at_risk": False}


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


def test_two_days_leave_a_month(db, ivan):
    a, p, n = ivan
    today = reads.game_day("krillion", p, NOW)
    for k in (3, 5):  # two days already taken this month
        db.add(DayOff(person_id=p.id, day=today.replace(day=k), kind="leave"))
    db.commit()
    a.post("/pastes", {"text": KRILLION.format(n=n - 2, score=300)})
    (offer,) = a.get("/boards/soup/today").json["time_off"]["offers"]
    assert offer["left"] == 0
    r = a.post("/boards/soup/time-off", {"day": offer["day"]})
    assert r.status_code == 409 and "both days" in r.json["error"]


def test_a_closed_day_is_a_comp_off(db, ivan, app):
    """boredroom was down: the closed day is free, and open for a week, not just yesterday."""
    a, p, n = ivan
    today = reads.game_day("krillion", p, NOW)
    shut = today - timedelta(days=3)
    for back in (1, 2, 4, 5):  # missed only the day it was down
        a.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    db.add_all([DayOff(person_id=p.id, day=today.replace(day=k), kind="leave") for k in (3, 5)])  # no leave left
    timeoff.close(db, shut, "boredroom was down")
    db.commit()
    (offer,) = a.get("/boards/soup/today").json["time_off"]["offers"]
    assert (offer["day"], offer["kind"], offer["note"]) == (shut.isoformat(), "comp_off", "boredroom was down")
    assert offer["saves"][0]["tenure"] == 4
    r = a.post("/boards/soup/time-off", {"day": shut.isoformat()})
    assert r.status_code == 200, r.json
    assert r.json["items"][0]["tenure"] == {"days": 4, "at_risk": True}
    assert r.json["time_off"]["taken"][0] == {"day": shut.isoformat(), "kind": "comp_off"}
    assert db.query(DayOff).filter_by(person_id=p.id, day=shut).one().kind == "comp_off"


def test_a_day_off_takes_back_the_meeting_saying_it_ended(db, ivan):
    a, p, n = ivan
    for back in range(2, 10):  # eight days, then missed yesterday: a memo says it ended
        a.post("/pastes", {"text": KRILLION.format(n=n - back, score=300)})
    a.put("/boards/soup/agenda/krillion")
    a.get("/boards/soup/today")
    board = db.query(Board).one()
    from boredroom import memos
    memos.refresh(db, board, p, NOW)
    db.commit()
    assert db.query(Memo).filter_by(kind="ended").count() == 1
    yesterday = reads.game_day("krillion", p, NOW) - timedelta(days=1)
    assert a.post("/boards/soup/time-off", {"day": yesterday.isoformat()}).status_code == 200
    db.expire_all()
    assert db.query(Memo).filter_by(kind="ended").count() == 0
    memos.refresh(db, board, p, NOW)
    assert db.query(Memo).filter_by(kind="ended").count() == 0  # and doesn't say it again
