"""A one-off push to everyone on a board with reminders on: "boredroom is back", say. Only
ever sent on the developer's word, once per board and title (push_log keeps the key).

    docker exec boredroom-stage python scripts/announce.py BOARD "title" "body" [--link /b/BOARD] [--send]
                                                                              (production: boredroom)
Without --send it lists who would get it and sends nothing."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from boredroom import reminders  # noqa: E402
from boredroom.config import Config  # noqa: E402
from boredroom.db import make_engine, make_sessionmaker  # noqa: E402
from boredroom.models import Board, Membership, PushSubscription  # noqa: E402
from boredroom.push import Push, deliver, webpush_sender  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("title")
    ap.add_argument("body")
    ap.add_argument("--link")
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()
    cfg = Config()
    with make_sessionmaker(make_engine(cfg.database_url))() as s:
        board = s.scalar(select(Board).where(Board.slug == a.board))
        if board is None:
            sys.exit(f"no board {a.board}")
        pushable = set(s.scalars(select(PushSubscription.person_id).distinct()))
        seats = [m for m in board.memberships if m.left_at is None and m.person_id in pushable]
        print(f"{len(seats)} of {sum(m.left_at is None for m in board.memberships)} members take pushes: "
              + ", ".join(sorted(m.nickname for m in seats)))
        print(f"  {a.title}\n  {a.body}")
        if not a.send:
            print("(not sent: add --send)")
            return
        key = f"announce:{board.slug}:{re.sub(r'[^a-z0-9]+', '-', a.title.lower())[:120]}"
        push = Push(a.title, a.body, a.link or f"/b/{board.slug}", tag="announce")
        sent = 0
        for m in seats:
            if not reminders._claim(s, m.person_id, "announce", [key]):
                continue
            ok = deliver(s, m.person_id, push, cfg, webpush_sender)
            reminders._mark(s, m.person_id, [key], "sent" if ok else "failed")
            sent += bool(ok)
            s.commit()
        print(f"sent to {sent} {'person' if sent == 1 else 'people'}.")


if __name__ == "__main__":
    main()
