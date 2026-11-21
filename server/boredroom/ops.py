"""The operator's console: how boredroom is doing, in one read, and the operator's own
bookkeeping on two worklists: notes to the developer (open, done, spam; read or not) and
requests for games boredroom can't read yet (open, done, spam).

    GET  /api/v1/ops                       everything, cached for 30 s (the two worklists are always fresh)
    POST /api/v1/ops/feedback/<id>         {"status": "open|done|spam"} or {"seen": true}
    POST /api/v1/ops/game-requests/<id>    {"status": "open|done|spam"}

Both take `Authorization: Bearer <BOREDROOM_OPS_TOKEN>`; without that setting the routes
are a plain 404. Nothing here writes anything a player sees: answering a note stays with
scripts/reply.py, one approved answer at a time."""
from __future__ import annotations

import hmac
import threading
import time as clock_s
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import news, reads, reminders, throttle
from .errors import ApiError, fail
from .models import (AuthToken, Board, Closure, DayOff, Feedback, GameRequest, Membership, Memo, MemoDismissal,
                     Paste, Person, PushLog, PushSubscription, Result, ThrottleHit, utcnow)
from .parser import REGISTRY

ops = Blueprint("ops", __name__, url_prefix="/api/v1/ops")
CACHE_FOR = 30  # seconds
STATUSES = ("open", "done", "spam")
CLOSED_SHOWN = 20  # a worklist shows everything open, and this many of the latest done (never spam)
SOURCES = {"share": "share", "extension": "extension", "paste": "typed"}  # imports aren't counted
_cache: dict[str, Any] = {}
_lock = threading.Lock()


@ops.errorhandler(ApiError)
def _error(e: ApiError):
    return jsonify({"ok": False, "error": e.description}), e.code


@ops.before_request
def _operator_only():
    token = current_app.config["BOREDROOM"].ops_token
    if not token:
        fail(404, "not found")
    ip = request.headers.get("CF-Connecting-IP") or request.remote_addr or "?"
    key = f"ops-miss:{ip}"
    if throttle.count(g.db, key, 3600) >= 20:
        fail(429, "too many wrong tokens; try again in an hour")
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(given.encode(), token.encode()):
        throttle.note(g.db, key)
        g.db.commit()
        fail(401, "the ops token is missing or wrong")


def iso(t: datetime | None) -> str | None:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def now() -> datetime:
    return current_app.config.get("CLOCK", lambda: None)() or utcnow()


# -- the read -----------------------------------------------------------------------

@ops.get("")
def console():
    t = now()
    fixed = "CLOCK" in current_app.config  # tests: never serve another test's numbers
    with _lock:
        hit = _cache.get("stats")
        if fixed or not hit or clock_s.monotonic() - hit[0] > CACHE_FOR:
            hit = (clock_s.monotonic(), stats(g.db, t))
            if not fixed:
                _cache["stats"] = hit
    return jsonify({**hit[1], "feedback": feedback(g.db), "game_requests": game_requests(g.db)})


def stats(s: Session, t: datetime) -> dict[str, Any]:
    cfg = current_app.config["BOREDROOM"]
    tz = ZoneInfo(cfg.default_tz)
    today = t.astimezone(tz).date()
    midnight = datetime.combine(today, time.min, tz)
    week, day = t - timedelta(days=7), t - timedelta(hours=24)
    live = Result.withdrawn_at.is_(None)

    kinds = dict(s.execute(select(Person.kind, func.count()).group_by(Person.kind)).all())
    new_7d = s.scalar(select(func.count()).select_from(Person).where(Person.created_at >= week, Person.kind != "placeholder"))

    def seen_since(since: datetime) -> int:
        return s.scalar(select(func.count(func.distinct(AuthToken.person_id))).where(AuthToken.last_seen >= since)) or 0

    def results_since(since: datetime | None = None) -> int:
        q = select(func.count()).select_from(Result).where(live)
        return s.scalar(q.where(Result.filed_at >= since) if since else q) or 0

    by_hour = [0] * 24
    for (filed,) in s.execute(select(Result.filed_at).where(live, Result.filed_at >= midnight)):
        by_hour[filed.astimezone(tz).hour] += 1

    def top(since: datetime | None) -> list[dict[str, Any]]:
        q = select(Result.game_id, func.count().label("n")).where(live)
        q = q.where(Result.filed_at >= since) if since else q
        return [{"game": gid, "plays": n} for gid, n in
                s.execute(q.group_by(Result.game_id).order_by(func.count().desc(), Result.game_id).limit(5))]
    tops = {"today": top(midnight), "d7": top(week), "all": top(None)}

    sources = {"share": 0, "extension": 0, "typed": 0}
    for src, n in s.execute(select(Paste.source, func.count()).join(Result, Paste.id == Result.paste_ids[1])
                            .where(live, Result.filed_at >= week).group_by(Paste.source)):
        if src in SOURCES:
            sources[SOURCES[src]] += n

    best = s.execute(select(Person.username, Result.puzzle_day, func.count().label("n")).join(Person, Person.id == Result.person_id)
                     .where(live, Result.puzzle_day > today - timedelta(days=7), Result.puzzle_day <= today)
                     .group_by(Person.username, Result.puzzle_day).order_by(func.count().desc(), Result.puzzle_day.desc()).limit(1)).first()
    first = s.scalar(select(func.min(Result.puzzle_day)).where(live))

    busiest = s.execute(select(Board.slug, func.count(Result.id).label("n"))
                        .join(Membership, (Membership.board_id == Board.id) & Membership.left_at.is_(None))
                        .join(Result, (Result.person_id == Membership.person_id) & live & (Result.filed_at >= week))
                        .group_by(Board.slug).order_by(func.count(Result.id).desc(), Board.slug).limit(1)).first()

    month = today.replace(day=1)
    offs = dict(s.execute(select(DayOff.kind, func.count()).where(DayOff.day >= month, DayOff.day <= today).group_by(DayOff.kind)).all())

    sent = dict(s.execute(select(PushLog.kind, func.count()).where(PushLog.created_at >= day, PushLog.status == "sent").group_by(PushLog.kind)).all())

    return {
        "release": {"latest": news.LATEST.id, "commit": cfg.commit},
        "people": {"account": kinds.get("account", 0), "guest": kinds.get("guest", 0),
                   "placeholder": kinds.get("placeholder", 0), "new_7d": new_7d or 0},
        "active": {"today": seen_since(midnight), "d7": seen_since(week),
                   "devices_24h": s.scalar(select(func.count()).select_from(AuthToken).where(AuthToken.last_seen >= day)) or 0},
        "results": {
            "today": results_since(midnight), "d7": results_since(week), "all": results_since(),
            "first": first.isoformat() if first else None,
            "by_hour": by_hour,
            "top_games": tops,
            "top_games_7d": tops["d7"],  # the old key, until the console reads top_games
            "sources_7d": sources,
            "best_day_7d": {"username": best[0], "count": best[2], "date": best[1].isoformat()} if best else None,
        },
        "boards": {"count": s.scalar(select(func.count()).select_from(Board)) or 0,
                   "busiest_7d": {"slug": busiest[0], "results": busiest[1]} if busiest else None},
        "memos": {"d7": dict(s.execute(select(Memo.kind, func.count()).where(Memo.created_at >= week).group_by(Memo.kind)).all()),
                  "dismissed_7d": s.scalar(select(func.count()).select_from(MemoDismissal).where(MemoDismissal.dismissed_at >= week)) or 0},
        "time_off": {"pto_month": offs.get("pto", 0), "comp_offs": offs.get("comp_off", 0),
                     "closures_upcoming": s.scalar(select(func.count()).select_from(Closure).where(Closure.day >= today)) or 0},
        "push": {"sent_24h": sent,
                 "failed_24h": s.scalar(select(func.count()).select_from(PushLog).where(PushLog.created_at >= day, PushLog.status == "failed")) or 0,
                 "subscriptions": s.scalar(select(func.count()).select_from(PushSubscription)) or 0,
                 "scheduler_ok": reminders.healthy(s, t) if cfg.scheduler and cfg.push else None},
        "throttle": {"hits_1h": s.scalar(select(func.count()).select_from(ThrottleHit).where(ThrottleHit.at >= t - timedelta(hours=1))) or 0},
        "tenure": longest_tenure(s, t),
    }


def longest_tenure(s: Session, t: datetime) -> dict[str, Any]:
    """The longest tenure running right now, anyone's, in its game's units (days, or weeks)."""
    days: dict[tuple[int, str], set[date]] = defaultdict(set)
    for pid, gid, d in s.execute(select(Result.person_id, Result.game_id, Result.puzzle_day)
                                 .where(Result.withdrawn_at.is_(None), Result.puzzle_day.is_not(None))):
        if gid in REGISTRY:
            days[(pid, gid)].add(d)
    people = {p.id: p for p in s.scalars(select(Person).where(Person.id.in_({pid for pid, _ in days})))} if days else {}
    away = reads.leave_days(s, list(people))
    best: tuple[int, str | None] = (0, None)
    for (pid, gid), ds in days.items():
        G = REGISTRY[gid]
        run = reads.tenure(ds, G.reset.game_day(t, people[pid].tz), G.reset.every, away[pid])[0]
        if run > best[0] or run == best[0] and best[1] is not None and gid < best[1]:
            best = (run, gid)
    return {"game": best[1], "days": best[0]}


# -- notes to the developer ---------------------------------------------------------

def item(f: Feedback, who: str | None) -> dict[str, Any]:
    return {"id": f.id, "kind": f.kind, "text": f.text, "board": f.board, "release": f.release,
            "created_at": iso(f.created_at), "status": f.status, "seen": f.seen_at is not None,
            "username": who, "replied": f.reply is not None, "reply_read": f.reply_read_at is not None}


def worklist(s: Session, model, shape) -> dict[str, Any]:
    """Everything open, newest first, then the latest done ones. Spam stays out."""
    q = select(model, Person.username).outerjoin(Person, Person.id == model.person_id).order_by(model.created_at.desc(), model.id.desc())
    rows = s.execute(q.where(model.status == "open")).all() + s.execute(q.where(model.status == "done").limit(CLOSED_SHOWN)).all()
    return {"open": s.scalar(select(func.count()).select_from(model).where(model.status == "open")) or 0,
            "items": [shape(x, who) for x, who in rows]}


def feedback(s: Session) -> dict[str, Any]:
    return worklist(s, Feedback, item)


def request_item(r: GameRequest, who: str | None) -> dict[str, Any]:
    return {"id": r.id, "game": r.name or r.link, "username": who, "created_at": iso(r.created_at), "status": r.status}


def game_requests(s: Session) -> dict[str, Any]:
    return worklist(s, GameRequest, request_item)


def status_of(b: Any) -> str:
    if not isinstance(b, dict) or b.get("status") not in STATUSES:
        fail(400, 'send {"status": "open|done|spam"}')
    return b["status"]


@ops.post("/game-requests/<int:rid>")
def game_request_mark(rid: int):
    status = status_of(request.get_json(silent=True))
    r = g.db.get(GameRequest, rid)
    if r is None:
        fail(404, f"no game request {rid}")
    r.status = status
    g.db.commit()
    who = g.db.scalar(select(Person.username).where(Person.id == r.person_id)) if r.person_id else None
    return jsonify({"ok": True, "item": request_item(r, who)})


@ops.post("/feedback/<int:fid>")
def feedback_mark(fid: int):
    b = request.get_json(silent=True)
    if not isinstance(b, dict) or not ({"status", "seen"} & b.keys()):
        fail(400, 'send {"status": "open|done|spam"} or {"seen": true}')
    f = g.db.get(Feedback, fid)
    if f is None:
        fail(404, f"no note {fid}")
    if "status" in b:
        if b["status"] not in STATUSES:
            fail(400, "status is open, done or spam")
        f.status = b["status"]
    if "seen" in b:
        if b["seen"] is not True:
            fail(400, "seen only takes true")
        f.seen_at = f.seen_at or now()
    g.db.commit()
    who = g.db.scalar(select(Person.username).where(Person.id == f.person_id)) if f.person_id else None
    return jsonify({"ok": True, "item": item(f, who)})
