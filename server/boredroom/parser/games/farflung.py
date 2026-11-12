from datetime import date

from ..core import Game, Metric, Reset
from ..text import number


class Farflung(Game):
    """Five places a day, each pin scored by how few people would have picked it: from Miss
    and Common up to Farflung. The score is km travelled, capped at 500. "Farflung ∞" is
    the endless mode, not the daily, so it never matches."""
    id = "farflung"
    name = "farflung"
    header = r"^Farflung #\d+"
    links = ("farflung.game",)
    play = "https://farflung.game/"
    anchor = (1, date(2026, 10, 5))  # the game's own epoch: #1 is 2026-10-05
    reset = Reset()  # the game counts days by the player's own calendar date
    metrics = (Metric("distance", "distance", "high", max=500, unit="km"),)
    ranker = ("distance",)
    glossary = {"farflung": "the rarest pin there is"}

    TIERS = ("Miss", "Common", "Well known", "Uncommon", "Rare", "Elusive", "Farflung")

    def extract(self, b, r, ctx):
        m = b.find(r"Farflung #(\d+)\s*·\s*([\d,.]+)\s*/\s*[\d,.]+\s*km(\**)")
        r.puzzle = int(m[1])
        r.metric("distance", number(m[2]))
        if m[3]:  # one * per house rule turned off (names, borders, clock)
            r.extras["rules_changed"] = len(m[3])
        tier = "|".join(self.TIERS)
        pins = b.find(rf"^\s*((?:{tier})(?:\s*·\s*(?:{tier}))+)\s*$")
        if pins:
            names = [p.strip() for p in pins[1].split("·")]
            r.detail("pins", names)
            if "Farflung" in names:
                r.highlight("farflung")
        b.use_links("farflung.game")
