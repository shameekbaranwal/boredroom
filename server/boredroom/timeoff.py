"""Time off: keeping a tenure through a day you missed.

Everyone has PER_MONTH days' leave a calendar month. A day's leave covers yesterday, the
puzzle that closed last, and only a day it would save a tenure on. Tenure steps over a
day on leave: it doesn't count, and it doesn't end anything (reads.tenure).

A day the office was closed (boredroom was down: a Closure) is a comp off instead: free,
and open for COMP_OFF_FOR days after, whichever puzzle has closed since.

Time off is yours, not a board's: results are filed once for every board, so the tenures it
keeps are kept everywhere. Weekly games have a week to play and take no leave."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import any_, func, select
from sqlalchemy.orm import Session

from . import reads
from .errors import fail
from .models import Agenda, Board, Closure, DayOff, Memo, Person, utcnow
from .parser import REGISTRY

PER_MONTH = 2
COMP_OFF_FOR = timedelta(days=7)


def _month(d: date) -> tuple[date, date]:
    first = d.replace(day=1)
    return first, (first + timedelta(days=32)).replace(day=1)


def left(s: Session, person: Person, on: date) -> int:
    """Days' leave left in the month of `on`."""
    a, b = _month(on)
    used = s.scalar(select(func.count()).select_from(DayOff).where(
        DayOff.person_id == person.id, DayOff.kind == "leave", DayOff.day >= a, DayOff.day < b))
    return max(0, PER_MONTH - (used or 0))


def _closures(s: Session, now: datetime) -> dict[date, str]:
    since = (now - COMP_OFF_FOR).date() - timedelta(days=1)
    return {c.day: c.note for c in s.scalars(select(Closure).where(Closure.day >= since))}


def _saves(s: Session, board: Board, person: Person, day: date, now: datetime,
           away: set[date]) -> list[tuple[str, int]]:
    """[(game, tenure it would keep)] for the daily games on your agenda here that a day
    off on `day` would save: the tenure runs longer with it than without."""
    out = []
    for g in s.scalars(select(Agenda.game_id).where(Agenda.board_id == board.id, Agenda.person_id == person.id)):
        game = REGISTRY.get(g)
        if game is None or game.weekly() or game.ignore:
            continue
        cur = reads.game_day(g, person, now)
        if day >= cur:
            continue
        days = reads._days(s, g, [person.id], cur)[person.id]
        if day in days:
            continue
        before = reads.tenure(days, cur, 1, away)[0]
        after = reads.tenure(days, cur, 1, away | {day})[0]
        if after > before:
            out.append((g, after))
    return sorted(out, key=lambda x: (-x[1], x[0]))


def _yesterdays(s: Session, board: Board, person: Person, now: datetime) -> set[date]:
    """The day before each daily game's current one: what a day's leave may cover."""
    out = set()
    for g in s.scalars(select(Agenda.game_id).where(Agenda.board_id == board.id, Agenda.person_id == person.id)):
        game = REGISTRY.get(g)
        if game is not None and not game.weekly():
            out.add(reads.game_day(g, person, now) - timedelta(days=1))
    return out


def state(s: Session, board: Board, person: Person, now: datetime | None = None) -> dict[str, Any]:
    """For the agenda: leave left this month, and what you could take now.
    offers: [{day, kind: leave|comp_off, note, saves: [{game, name, tenure}], left}]."""
    now = now or utcnow()
    away = reads.leave_days(s, [person.id])[person.id]
    closed = _closures(s, now)
    offers = []
    for day in sorted((set(closed) | _yesterdays(s, board, person, now)) - away, reverse=True):
        comp = day in closed
        if not comp and day not in _yesterdays(s, board, person, now):
            continue
        saves = _saves(s, board, person, day, now, away)
        if not saves:
            continue
        offers.append({"day": day.isoformat(), "kind": "comp_off" if comp else "leave",
                       "note": closed.get(day, ""), "left": left(s, person, day),
                       "saves": [{"game": g, "name": REGISTRY[g].name, "tenure": n} for g, n in saves]})
    today = now.astimezone(ZoneInfo(person.tz)).date()
    recent = sorted((d for d in away if d >= today - timedelta(days=7)), reverse=True)
    kinds = dict(s.execute(select(DayOff.day, DayOff.kind).where(DayOff.person_id == person.id, DayOff.day.in_(recent))).all()) if recent else {}
    return {"per_month": PER_MONTH, "left": left(s, person, today), "offers": offers,
            "taken": [{"day": d.isoformat(), "kind": kinds[d]} for d in recent]}


def take(s: Session, board: Board, person: Person, day: date, now: datetime | None = None) -> DayOff:
    """Takes `day` off: a comp off if the office was closed then, else a day's leave."""
    now = now or utcnow()
    if s.get(DayOff, (person.id, day)) is not None:
        fail(409, "you're already on leave that day")
    away = reads.leave_days(s, [person.id])[person.id]
    if not _saves(s, board, person, day, now, away):
        fail(409, "nothing to keep: no tenure of yours ends on that day")
    if day in _closures(s, now):
        kind = "comp_off"
    elif day in _yesterdays(s, board, person, now):
        if left(s, person, day) <= 0:
            fail(409, f"you've taken both days' leave for {day:%B}" if PER_MONTH == 2
                 else f"no leave left for {day:%B}")
        kind = "leave"
    else:
        fail(409, "leave covers yesterday only")
    row = DayOff(person_id=person.id, day=day, kind=kind, taken_at=now)
    s.add(row)
    # the meeting may already have reported a tenure ending that day; it didn't
    for m in s.scalars(select(Memo).where(Memo.kind == "ended", person.id == any_(Memo.subjects))):
        if m.facts.get("gap") == day.isoformat():
            s.delete(m)
    s.flush()
    return row


def close(s: Session, day: date, note: str = "") -> Closure:
    """Declares `day` closed (boredroom was down): everyone may take it as a comp off."""
    row = s.get(Closure, day) or Closure(day=day)
    row.note = note
    s.add(row)
    s.flush()
    return row
