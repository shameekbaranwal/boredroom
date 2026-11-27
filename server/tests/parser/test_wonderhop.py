"""Wonderhop's "my day" card: one result per part played, none for the whole."""
DAY = ("Wonderhop #54 · 1780/2800\n☁️ ⭐⭐⭐🟧⭐🟧🟥 470\n🌊 ⭐🟧🟥🟧⭐🟩⭐ 450\n⏳ ⭐🟨🟨🟩⭐⭐⬜ 500\n"
       "🔮 🟨🟩⬜🟨⭐⬜🟨 360\nRarest answer: 0.01% 🤯\n"
       "Can you beat it? https://wonderhop.io/?defi=54C470A450P500F360&c=copie")
HALF = ("Wonderhop #54 · 1270/2800\n☁️ ⭐⭐⭐⭐⭐⭐⭐ 700\n🌊 🟩🟩⭐🟧⭐🟩⭐ 570\n⏳ ⬜⬜⬜⬜⬜⬜⬜ 😢\n"
        "🔮 ⬜⬜⬜⬜⬜⬜⬜ 😢\nRarest answer: 0.01% 🤯\nCan you beat it? https://wonderhop.io/?defi=54C700A570&c=copie")


def scores(parsed):
    return {r.game: r.metrics["score"] for r in parsed.results}


def test_my_day_splits_into_parts(p):
    got = p(DAY)
    assert scores(got) == {"wonderhop_sky": 470, "wonderhop_abyss": 450, "wonderhop_past": 500, "wonderhop_future": 360}
    assert all(r.puzzle == 54 and r.confidence == "exact" and r.raw == DAY for r in got.results)
    assert got.results[0].field_value("answers") == "⭐⭐⭐🟧⭐🟧🟥"
    assert not got.unknown and not got.note and all(r.comment == "" for r in got.results)


def test_parts_not_played_are_left_out(p):
    got = p(HALF)
    assert scores(got) == {"wonderhop_sky": 700, "wonderhop_abyss": 570}
    assert got.results[0].highlights == ["perfect"]


def test_link_fills_a_mangled_line(p):
    got = p(DAY.replace("🔮 🟨🟩⬜🟨⭐⬜🟨 360\n", ""))
    assert scores(got)["wonderhop_future"] == 360


def test_link_disagreeing_is_inferred(p):
    got = p(DAY.replace("defi=54C470", "defi=54C480"))
    sky = got.results[0]
    assert sky.metrics["score"] == 470 and sky.confidence == "inferred"


def test_a_comment_after_the_card_stays(p):
    got = p(HALF + "\nsky was easy")
    assert got.results[0].comment == "sky was easy"
