"""Time off: keeping a tenure through a day you missed.

Paid time off (pto): everyone earns a day each month they're here, from the month they
joined, and unused days carry over, BANK at most. A day of pto covers yesterday, the
puzzle that closed last, and only a day it would save a tenure on.

Comp off: a day the office was closed is free, and open for COMP_OFF_FOR after, whichever
puzzle has closed since. The office closes for everyone when boredroom was down
(scripts/close.py), or for one board when its chair calls it (a Closure with a board).

Tenure steps over a day off: it doesn't count, and it doesn't end anything
(reads.tenure). Time off is yours, not a board's: results are filed once for every
board, so the tenures it keeps are kept everywhere. Weekly games have a week to play and
take no time off."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import any_, select
from sqlalchemy.orm import Session

from . import reads
from .errors import fail
from .models import Agenda, Board, Closure, DayOff, Membership, Memo, Person, utcnow
from .parser import REGISTRY

PER_MONTH = 1  # days of pto earned a month
BANK = 3  # the most that carries over
COMP_OFF_FOR = timedelta(days=7)
CHAIR_BACK = 6  # a chair may close today or one of the six days before


def _next_month(d: date) -> date:
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1)


def local_today(person: Person, now: datetime) -> date:
    return now.astimezone(ZoneInfo(person.tz)).date()


def banked(s: Session, person: Person, now: datetime) -> int:
    """Days of pto in the bank: one a month since you joined, less what you took, at most BANK."""
    today = local_today(person, now)
    used = Counter(d.replace(day=1) for d in s.scalars(select(DayOff.day).where(
        DayOff.person_id == person.id, DayOff.kind == "pto")))
    m = min(person.created_at.astimezone(ZoneInfo(person.tz)).date(), today).replace(day=1)
    bal = 0
    while m <= today:
        bal = max(0, min(BANK, bal + PER_MONTH) - used[m])
        m = _next_month(m)
    return bal


def _boards(s: Session, person: Person) -> list[int]:
    return list(s.scalars(select(Membership.board_id).where(Membership.person_id == person.id, Membership.left_at.is_(None))))


def closures(s: Session, person: Person, now: datetime) -> dict[date, Closure]:
    """The closed days open to you as a comp off: everyone's, and your boards'."""
    since = (now - COMP_OFF_FOR).date() - timedelta(days=1)
    rows = s.scalars(select(Closure).where(Closure.day >= since, (Closure.board_id.is_(None)) | (
        Closure.board_id.in_(_boards(s, person)))).order_by(Closure.board_id.is_not(None), Closure.id))
    out: dict[date, Closure] = {}
    for c in rows:
        out.setdefault(c.day, c)  # boredroom's own closure first, then the first board's
    return out


def _daily(s: Session, board: Board, person: Person) -> list[str]:
    return [g for g in s.scalars(select(Agenda.game_id).where(Agenda.board_id == board.id, Agenda.person_id == person.id))
            if g in REGISTRY and not REGISTRY[g].weekly() and not REGISTRY[g].ignore]


def saves(s: Session, games: list[str], person: Person, day: date, now: datetime,
          away: set[date]) -> list[tuple[str, int]]:
    """[(game, tenure it would keep)] for the daily `games` that a day off on `day` would
    save: the tenure runs longer with it than without. Longest first."""
    out = []
    for g in games:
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


def _yesterdays(games: list[str], person: Person, now: datetime) -> set[date]:
    """The day before each daily game's current one: what pto may cover."""
    return {reads.game_day(g, person, now) - timedelta(days=1) for g in games}


def _note(s: Session, c: Closure) -> str:
    if c.note:
        return c.note
    if c.board_id is None:
        return "boredroom was down"
    m = s.get(Membership, (c.board_id, c.declared_by)) if c.declared_by else None
    return f"{m.nickname if m else 'the chair'} closed the {s.get(Board, c.board_id).name} office"


def offers(s: Session, board: Board, person: Person, now: datetime) -> list[dict[str, Any]]:
    """What you could take now: [{day, kind: pto|comp_off, note, saves: [{game, name, tenure}]}],
    newest first."""
    games = _daily(s, board, person)
    away = reads.leave_days(s, [person.id])[person.id]
    closed = closures(s, person, now)
    yesterdays = _yesterdays(games, person, now)
    out = []
    for day in sorted((set(closed) | yesterdays) - away, reverse=True):
        kept = saves(s, games, person, day, now, away)
        if kept:
            out.append({"day": day.isoformat(), "kind": "comp_off" if day in closed else "pto",
                        "note": _note(s, closed[day]) if day in closed else "",
                        "saves": [{"game": g, "name": REGISTRY[g].name, "tenure": n} for g, n in kept]})
    return out


def state(s: Session, board: Board, person: Person, now: datetime | None = None) -> dict[str, Any]:
    """For the agenda: your bank of pto, what you could take now, and your recent days off."""
    now = now or utcnow()
    today = local_today(person, now)
    recent = s.scalars(select(DayOff).where(DayOff.person_id == person.id, DayOff.day >= today - timedelta(days=30))
                       .order_by(DayOff.day.desc())).all()
    return {"banked": banked(s, person, now), "per_month": PER_MONTH, "bank": BANK,
            "offers": offers(s, board, person, now),
            "taken": [{"day": d.day.isoformat(), "kind": d.kind} for d in recent]}


def take(s: Session, board: Board, person: Person, day: date, now: datetime | None = None) -> DayOff:
    """Takes `day` off: a comp off if the office was closed then, else a day of pto."""
    now = now or utcnow()
    if s.get(DayOff, (person.id, day)) is not None:
        fail(409, "you already had that day off")
    games = _daily(s, board, person)
    away = reads.leave_days(s, [person.id])[person.id]
    if not saves(s, games, person, day, now, away):
        fail(409, "nothing to keep: no tenure of yours ends on that day")
    if day in closures(s, person, now):
        kind = "comp_off"
    elif day in _yesterdays(games, person, now):
        if banked(s, person, now) <= 0:
            fail(409, "no paid time off in the bank. a day comes each month.")
        kind = "pto"
    else:
        fail(409, "paid time off covers yesterday only")
    row = DayOff(person_id=person.id, day=day, kind=kind, taken_at=now)
    s.add(row)
    # the meeting may already have reported a tenure ending that day; it didn't
    for m in s.scalars(select(Memo).where(Memo.kind == "ended", person.id == any_(Memo.subjects))):
        if m.facts.get("gap") == day.isoformat():
            s.delete(m)
    s.flush()
    return row


def close(s: Session, day: date, note: str = "", board: Board | None = None, by: Person | None = None) -> Closure:
    """Closes the office on `day`: for everyone (boredroom was down), or for `board`."""
    bid = board.id if board else None
    row = s.scalar(select(Closure).where(Closure.day == day, Closure.board_id.is_(None) if bid is None
                                         else Closure.board_id == bid))
    if row is None:
        row = Closure(day=day, board_id=bid, declared_by=by.id if by else None)
        s.add(row)
    row.note = note
    s.flush()
    return row


def board_closures(s: Session, board: Board, now: datetime) -> list[dict[str, Any]]:
    """The board's closed days of the last month, and boredroom's, newest first, for the bylaws."""
    since = (now - timedelta(days=30)).date()
    rows = s.scalars(select(Closure).where(Closure.day >= since, (Closure.board_id == board.id) | Closure.board_id.is_(None))
                     .order_by(Closure.day.desc()))
    return [{"day": c.day.isoformat(), "board": c.board_id is not None, "note": _note(s, c)} for c in rows]


def chair_close(s: Session, board: Board, chair: Person, day: date, on: bool, now: datetime | None = None) -> None:
    """The chair closes the board's office on `day` (today or the six before), or reopens it.
    Comp offs already taken stay taken."""
    now = now or utcnow()
    today = local_today(chair, now)
    if not today - timedelta(days=CHAIR_BACK) <= day <= today:
        fail(400, "the chair closes today or one of the six days before")
    if on:
        close(s, day, "", board, chair)
    else:
        row = s.scalar(select(Closure).where(Closure.day == day, Closure.board_id == board.id))
        if row is not None:
            s.delete(row)
        s.flush()
