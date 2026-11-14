from datetime import date

from ..core import Game, Metric, Reset
from ..text import number


class Reborder(Game):
    """Four pairs of neighbouring countries a day, each scored out of 100. Only the daily
    world map is numbered; practice, challenge and the US or Ireland maps share as
    "Reborder Practice" or "Reborder Challenge" and never match."""
    id = "reborder"
    name = "reborder"
    header = r"^Reborder #\d+"
    links = ("reborder.app",)
    play = "https://reborder.app/"
    anchor = (1, date(2026, 1, 1))  # the game's own epoch: #1 is 2026-01-01
    reset = Reset()  # the game counts days by the player's own calendar date
    metrics = (Metric("score", "points", "high", max=400),)
    ranker = ("score",)

    def extract(self, b, r, ctx):
        r.puzzle = int(b.find(r"^Reborder #(\d+)")[1])
        total = b.find(r"^Total:\s*(\d[\d,]*)\s*/\s*400\b")
        r.metric("score", number(total[1]) if total else None)
        pairs = b.find_all(r"^\s*((?:[\U0001F1E6-\U0001F1FF]{2}){2})\s+(\d+)\s*$")
        if pairs:
            r.detail("pairs", [f"{m[1]} {m[2]}" for m in pairs])
        b.find(r"^Play:")
        b.use_links("reborder.app")
