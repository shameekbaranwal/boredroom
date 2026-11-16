"""Days the office was closed (boredroom was down): everyone may take one as a comp off,
for a week after, and keep the tenures it would have ended (boredroom/timeoff.py).

    docker exec boredroom-stage python scripts/close.py                       the closures so far
    docker exec boredroom-stage python scripts/close.py 2026-11-15 ["note"]   close a day
                                                                              (production: boredroom)
The note reads "<note>, so that day's on us" on the agenda; the default is "boredroom was down"."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from boredroom import timeoff  # noqa: E402
from boredroom.config import Config  # noqa: E402
from boredroom.db import make_engine, make_sessionmaker  # noqa: E402
from boredroom.models import Closure, DayOff  # noqa: E402


def main(args: list[str]) -> None:
    with make_sessionmaker(make_engine(Config().database_url))() as s:
        if args:
            day = date.fromisoformat(args[0])
            timeoff.close(s, day, args[1] if len(args) > 1 else "boredroom was down")
            s.commit()
            print(f"closed {day}.")
        for c in s.scalars(select(Closure).order_by(Closure.day)):
            n = s.scalar(select(func.count()).select_from(DayOff).where(DayOff.day == c.day, DayOff.kind == "comp_off"))
            print(f"{c.day} · {c.note or '(no note)'} · {n} took it")


if __name__ == "__main__":
    main(sys.argv[1:])
