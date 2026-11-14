from datetime import date

from ..core import Game, Metric, Reset
from ..text import number


class Mapster(Game):
    """Draw the day's country from memory; the drawing is scored out of 1000. The share
    gives the score with its medal and a line of banter that names the country, so that
    line is taken as part of the share, never as the player's comment."""
    id = "mapster"
    name = "mapster"
    header = r"^#Mapster #\d+"
    links = ("mapster.teuteuf.fr",)
    play = "https://mapster.teuteuf.fr/"
    anchor = (1, date(2025, 10, 1))  # the game's own epoch: #1 is 2025-10-01
    reset = Reset()  # the game counts days by the player's own calendar date
    metrics = (Metric("score", "points", "high", max=1000),)
    ranker = ("score",)

    # the game's medal for a score, as in its own share: under 400, 700, 800, 900, and above
    MEDALS = "🫟🎨🥉🥈🏅"
    BANTER = (
        r"looks like a potato\. Can you do better\?",
        r"^Today.s map was",
        r"my best shot.*draw today.s country\?",
        r"^Mapster challenge complete!",
        r"^My cartographer level today:",
    )

    def extract(self, b, r, ctx):
        r.puzzle = int(b.find(r"^#Mapster #(\d+)")[1])
        score = b.find(r"^Score:\s*(\S+)?\s*(\d[\d,]*)(?:\s*-\s*(.+?))?\s*$")
        r.metric("score", number(score[2]) if score else None)
        if score and score[3]:
            r.detail("medal", score[3].strip().lower())
        for line in self.BANTER:
            b.find(line)
        b.use_links("mapster.teuteuf.fr")
