"""Wonderhop: four daily games (sky, abyss, past, future), 7 questions each, up to 100 a
question. Each part is a game of its own, with its own board. The whole day, "wonderhop"
out of 2,800, is never parsed: the server builds it once all four parts are filed
(filing.sync_whole), so a part-way day never ranks against a full one.

Two share texts. One part on its own:

    Wonderhop #54 · ☁️ Sky 700/700
    ⭐⭐⭐⭐⭐⭐⭐
    Most common answer: 66.6% 👥
    🏆 1st/29,660

"My day", every part on one card, the ones not played as a row of ⬜ and 😢:

    Wonderhop #54 · 1270/2800
    ☁️ ⭐⭐⭐⭐⭐⭐⭐ 700
    🌊 🟩🟩⭐🟧⭐🟩⭐ 570
    ⏳ ⬜⬜⬜⬜⬜⬜⬜ 😢

Both end with a link whose `defi` spells the scores out: 54C700A570 (C sky, A abyss,
P past, F future; the letters are the French names).
"""
from __future__ import annotations

import re
from datetime import date, time

from ..core import Block, Game, Metric, Reset, Result
from ..text import number

TILES = "⭐🟩🟨🟧🟥⬜"  # perfect, excellent, great, ok, weak, nothing
T = f"[{TILES}]\ufe0f?"  # one tile
LINK = "wonderhop.io"
ANCHOR = (54, date(2026, 11, 27))
RESET = Reset("America/Montreal", time(0, 0))  # "questions change at midnight, Montreal time"
GLOSSARY = {"perfect": "all seven answers rated perfect, 700/700",
            "world #1": "first of everyone who played it, worldwide"}


def _emoji(e: str) -> str:
    """The part's emoji, with or without its variation selector."""
    return re.escape(e.rstrip("️")) + "️?"


class _Part(Game):
    family = "wonderhop"
    key = "number"
    anchor = ANCHOR
    reset = RESET
    links = (LINK,)
    play = "https://wonderhop.io/en/"
    metrics = (Metric("score", "points", "high", max=700),)
    ranker = ("score",)
    glossary = GLOSSARY
    emoji: str
    letter: str  # in the defi link
    word: str  # the English name on a single share

    def extract(self, b: Block, r: Result, ctx) -> None:
        m = b.find(rf"^Wonderhop #(\d+)\s*·\s*(?:{_emoji(self.emoji)}\s*)?\S*\s*(\d[\d,]*)\s*/\s*700\b")
        r.puzzle = int(m[1])
        r.metric("score", number(m[2]))
        grid = b.rows(TILES, min_len=7)
        if grid:
            _tiles(r, "".join(grid[0]))
        ans = b.find(r"^(\w[\w ]{0,30} answer):\s*(.{1,40})$")
        if ans:
            r.detail(ans[1].lower(), ans[2].strip())
        world = b.find(r"^\s*🏆\s*(\d[\d,]*)(?:st|nd|rd|th)?\s*/\s*(\d[\d,]*)")
        if world:
            place, of = number(world[1]), number(world[2])
            r.detail("worldwide", f"{place:,} of {of:,}", "public")
            r.extras["world"] = [place, of]
            if place == 1:
                r.highlight("world #1")
        _link(b, r)

    @classmethod
    def header_for(cls) -> str:
        return rf"^Wonderhop #\d+\s*·\s*(?:{_emoji(cls.emoji)}|\S*\s*{cls.word}\b)"


def _tiles(r: Result, tiles: str) -> None:
    r.detail("answers", tiles)
    if tiles == "⭐" * 7:
        r.highlight("perfect")


_DEFI = re.compile(r"defi=(\d+)((?:[CAPF]\d+)+)")


def _defi(text: str) -> tuple[int, dict[str, int]] | None:
    m = _DEFI.search(text)
    if not m:
        return None
    return int(m[1]), {k: int(v) for k, v in re.findall(r"([CAPF])(\d+)", m[2])}


def _link(b: Block, r: Result) -> None:
    """The link confirms the score; if the line was mangled it supplies it."""
    d = _defi(b.text)
    b.use_links(LINK)
    b.find(r"^Can you beat it\?")
    if not d:
        return
    part = REGISTRY_PARTS.get(r.game)
    v = d[1].get(part.letter) if part else None
    if v is not None and "score" not in r.metrics:
        r.metric("score", v)
        r.warn("score read from the link")
    elif v is not None and r.metrics.get("score") != v:
        r.warn(f"the link says {v}", "inferred")


class WonderhopSky(_Part):
    """☁️ sky: the most common answer."""
    id, name, emoji, letter, word = "wonderhop_sky", "wonderhop sky", "☁️", "C", "Sky"


class WonderhopAbyss(_Part):
    """🌊 abyss: the rarest answer."""
    id, name, emoji, letter, word = "wonderhop_abyss", "wonderhop abyss", "🌊", "A", "Abyss"


class WonderhopPast(_Part):
    """⏳ past: the oldest answer."""
    id, name, emoji, letter, word = "wonderhop_past", "wonderhop past", "⏳", "P", "Past"


class WonderhopFuture(_Part):
    """🔮 future: the newest answer."""
    id, name, emoji, letter, word = "wonderhop_future", "wonderhop future", "🔮", "F", "Future"


PARTS = (WonderhopSky, WonderhopAbyss, WonderhopPast, WonderhopFuture)
REGISTRY_PARTS = {p.id: p for p in PARTS}
for _p in PARTS:
    _p.header = _p.header_for()


class Wonderhop(Game):
    """The whole day: all four parts, out of 2,800. Built by the server from the parts;
    the "my day" card it reads is split into one result per part played."""
    id = "wonderhop"
    name = "wonderhop"
    family = "wonderhop"
    parts = tuple(p.id for p in PARTS)
    header = r"^Wonderhop #\d+\s*·\s*\d[\d,]*\s*/\s*2,?800\b"
    links = (LINK,)
    play = "https://wonderhop.io/en/"
    key = "number"
    anchor = ANCHOR
    reset = RESET
    metrics = (Metric("score", "points", "high", max=2800),)
    ranker = ("score",)
    glossary = {**GLOSSARY, "perfect day": "every answer in all four parts perfect, 2,800/2,800"}

    def explode(self, b: Block, ctx) -> list[Result]:
        puzzle = int(b.find(r"^Wonderhop #(\d+)")[1])
        d = _defi(b.text)
        out = []
        for part in PARTS:
            m = b.find(rf"^\s*{_emoji(part.emoji)}\s*({T}(?:\s*{T}){{6}})\s*(\d[\d,]*|😢)?\s*$")
            v = d[1].get(part.letter) if d else None
            if m and m[2] and m[2] != "😢":
                score = number(m[2])
            elif m is None and v is not None:
                score = v
            else:
                continue  # not played (or not on the card)
            r = Result(game=part.id, puzzle=puzzle)
            r.metric("score", score)
            if m:
                _tiles(r, m[1].replace(" ", "").replace("\ufe0f", ""))
            if v is not None and v != score:
                r.warn(f"the link says {v}", "inferred")
            out.append(r)
        rare = b.find(r"^(Rarest answer|Most common answer):\s*(.{1,40})$")
        for r in out:
            if rare:
                r.extras["day_note"] = f"{rare[1].lower()}: {rare[2].strip()}"
        b.use_links(LINK)
        b.find(r"^Can you beat it\?")
        return out

    def extract(self, b, r, ctx):  # never filed from a paste; see explode
        raise NotImplementedError

    @staticmethod
    def whole(parts: dict[str, Result], puzzle) -> Result:
        """The day's result from its four parts (all filed)."""
        r = Result(game="wonderhop", puzzle=puzzle, parser="wonderhop@1")
        r.metric("score", sum(p.metrics.get("score", 0) for p in parts.values()))
        r.detail("parts", " · ".join(f"{part.word.lower()} {int(parts[part.id].metrics.get('score', 0))}"
                                     for part in PARTS), "public")
        tiles = [f"{part.emoji} {parts[part.id].field_value('answers')}" for part in PARTS
                 if parts[part.id].field_value("answers")]
        if len(tiles) == 4:
            r.detail("answers", "\n".join(tiles))
        if r.metrics["score"] == 2800:
            r.highlight("perfect day")
        perfect = [part.word.lower() for part in PARTS if "perfect" in parts[part.id].highlights]
        if perfect and r.metrics["score"] != 2800:
            r.extras["perfect"] = perfect
        if any(p.confidence != "exact" for p in parts.values()):
            r.confidence = "inferred"
        return r
