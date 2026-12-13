import asyncio
from types import SimpleNamespace

from inforce.dates import by_notes, dated, on, stepping

REF, NAME = "Test Act 2010, section 1", "Test Act 2010, Part 1, section 1"


def wording(start, until, text, made_by=(), undated=()):
    return {"from": start, "until": until, "starts": None, "title": "Duty", "text": text, "undated": list(undated),
            "made_by": [{"by": by, "date": day, "detail": "words changed"} for by, day in made_by]}


def row(*later):
    return {"ref": REF, "wordings": [wording("2010-01-01", later[0]["from"], "(1)Old words.\n(2)More."), *later]}


def sources(r, date, printed="2010-01-01"):
    search = SimpleNamespace(corpus=SimpleNamespace(name_of={REF: NAME}))

    async def life(ref):
        return r
    search.life = life
    block = f"[1] {NAME}: Duty\nThis text applies from the version dated {printed} until the version dated 2020-01-01\n(1)Old words.\n(2)More."
    return asyncio.run(dated(search, [block], date))


def test_a_change_starts_on_the_day_its_note_gives_not_on_the_day_it_was_printed():
    r = row(wording("2020-01-01", None, "(1)New words.\n(2)More.", [("Change Act 2015", "2015-04-06")]))
    old, new = by_notes(r)["wordings"]
    assert (old["until"], new["from"], new["printed"]) == ("2015-04-06", "2015-04-06", "2020-01-01")
    assert [on(by_notes(r), d) for d in ("2009-12-31", "2015-04-05", "2015-04-06")] == [None, 0, 1]
    first, second = sources(r, "2018-01-01")        # search sent the old text: the law of the day is added before it
    assert first.startswith(f"[1] {NAME}: Duty\nThis text applies from 2015-04-06") and "(1)New words." in first
    assert "It applied until 2015-04-06" in second


def test_a_change_with_an_undated_note_is_not_moved():
    r = row(wording("2020-01-01", None, "(1)New words.", [("Change Act 2015", "2015-04-06")], undated=["Later Act 2018"]))
    old, new = by_notes(r)["wordings"]
    assert (old["until"], new["from"]) == ("2020-01-01", "2020-01-01")
    assert stepping(by_notes(r), "2018-01-01") == {"by": "Change Act 2015", "date": "2015-04-06", "whole_from": "2020-01-01"}
    assert stepping(by_notes(r), "2015-04-05") is None and stepping(by_notes(r), None) is None
    assert "Parts of it changed earlier: from 2015-04-06, Change Act 2015" in sources(r, "2018-01-01")[0]


def test_words_replaced_by_dots_are_given_back():
    r = row(wording("2013-10-01", None, "(1)Old words.\n(2). . . . . . . .", [("Change Act 2013", "2013-10-01")]))
    assert "Words that applied before 2013-10-01 and were then changed or taken out:\n(2)More." in sources(r, "2014-01-01")[0]


def test_a_date_before_the_oldest_version_is_said():
    r = row(wording("2020-01-01", None, "(1)New words."))
    assert "It is not the text of 2005-01-01: the oldest version held here is dated 2010-01-01" in sources(r, "2005-01-01")[0]
