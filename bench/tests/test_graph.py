import pytest

from bench.harness.corpus import Provision
from inforce.build import connect
from inforce.extract import to_facts
from inforce.plan import Plan, day, named, numbered, schedules
from inforce.query import GraphSearch, late, period, steps
from inforce.structure import Corpus, changes, facts


def text(number: str, version: str, words: str) -> Provision:
    return Provision(act="Test Act 2010", part="part_1", number=number, title="Title", version=version, text=words, place="Test Act 2010, Part 1")


SECTIONS = [
    text("1", "2010-01-01", "Old words"), text("1", "2015-01-01", "New words"), text("1", "2020-01-01", "New words"),
    text("2", "2010-01-01", "Gone later"), text("2", "2015-01-01", "Gone later"),
    text("3", "2015-01-01", "Added"), text("3", "2020-01-01", ". . . ."),
]


def test_a_wording_runs_until_the_text_changes_or_goes():
    runs = {ref: [(a, b) for a, b, _ in r] for ref, r in Corpus(SECTIONS).wordings("Test Act 2010, Part 1").items()}
    assert runs == {
        "Test Act 2010, section 1": [("2010-01-01", "2015-01-01"), ("2015-01-01", None)],
        "Test Act 2010, section 2": [("2010-01-01", "2020-01-01")],
        "Test Act 2010, section 3": [("2015-01-01", "2020-01-01"), ("2020-01-01", None)],
    }


def test_changes_between_versions():
    v = Corpus(SECTIONS).parts["Test Act 2010, Part 1"]
    assert changes(v["2010-01-01"], v["2015-01-01"]) == {"Test Act 2010, section 1": "amended", "Test Act 2010, section 3": "inserted"}
    assert changes(v["2015-01-01"], v["2020-01-01"]) == {"Test Act 2010, section 2": "removed", "Test Act 2010, section 3": "repealed"}


def test_changes_that_are_not_new_words():
    """Equality Act 2010 section 40 was printed in July 2010 and became law in October. A repealed paragraph keeps its heading."""
    place = "Test Act 2010, Schedule 1"
    old = {"a": Provision("t", "schedule_1", "4", "Heading", "2010-07-06", "Heading\n4 Words", place, "2010-10-01", 1), "b": text("5", "2010-07-06", "Heading\nWords")}
    new = {"a": Provision("t", "schedule_1", "4", "Heading", "2010-10-01", "Heading\n4 Words", place, "", 1), "b": Provision("t", "part_1", "5", "Heading", "2010-10-01", "Heading\n[F1] 5 . . . .", place, "", 1)}
    assert changes(old, new) == {"a": "came into force", "b": "repealed"}


def test_a_schedule_named_without_its_part_covers_all_its_parts():
    places = ["Test Act 2010, Schedule 5 Part 1", "Test Act 2010, Schedule 5 Part 2", "Test Act 2010, Schedule 15", "Test Act 2010, Part 5", "Other Act 2011, Schedule 5"]
    assert schedules("Under Schedule 5 to the Test Act 2010?", ["Test Act 2010"], places) == ("Test Act 2010, Schedule 5 Part 1", "Test Act 2010, Schedule 5 Part 2")
    assert schedules("Under Part 5?", ["Test Act 2010"], places) == ()


def test_extracted_facts_hang_on_the_wording():
    found = {"amendments": [{"instrument": "Finance Act 2014", "date": "2015-01-01", "detail": "words substituted"}],
             "refers_to": ["Test Act 2010, section 2(3)(a)", "Test Act 2010, section 1"], "defines": ["employer"]}
    got = to_facts("Test Act 2010, section 1", "Test Act 2010, section 1, wording from 2015-01-01", found)
    names = {(e.type, e.name) for e in got.entities}
    assert ("Provision", "Test Act 2010, section 2") in names and ("Provision", "Test Act 2010, section 1") not in names
    assert {r.type for r in got.relations} == {"AMENDED_BY", "REFERS_TO", "DEFINES"}
    assert next(r for r in got.relations if r.type == "AMENDED_BY").properties == {"date": "2015-01-01", "detail": "words substituted"}


def test_a_change_made_before_the_version_that_shows_it_is_flagged():
    wordings = [{"from": "2010-01-01", "made_by": []}, {"from": "2026-04-06", "made_by": [{"by": "Worker Protection Act 2023", "date": "2024-10-26"}]}]
    assert late(wordings, "2025-01-01") == {"by": "Worker Protection Act 2023", "date": "2024-10-26", "shown_from": "2026-04-06"}
    assert late(wordings, "2024-10-25") is None and late(wordings, "2026-04-06") is None and late(wordings, None) is None


def test_only_what_the_question_says_reaches_the_lookup():
    assert named("Equality Act 2010, section 40", "What does s.40 of the Equality Act say?")
    assert not named("Equality Act 2010, section 40", "What does section 40A of the Equality Act 2010 say?")
    assert not named("Equality Act 2010, section 40", "Since when must employers prevent sexual harassment?")
    assert named("Finance Act 2003, Schedule 7 paragraph 4A", "Schedule 7, para 4A") and not named("Finance Act 2003, Schedule 7 paragraph 4A", "Schedule 7, para 4")
    assert day("2012-03-01", "In March 2012?") and day("2024-04-05", "for the tax year 2023-24") and not day("2024-10-26", "Since when?")


def test_a_part_counts_only_when_the_question_gives_its_number():
    assert numbered("Test Act 2010, Schedule 4 Part 5", "in Schedule 4, Part 5")
    assert not numbered("Test Act 2010, Schedule 4 Part 5", "paragraph 6 of Schedule 4") and not numbered("Test Act 2010, Part 1", "Part 11")


def test_which_changes_a_question_asks_about():
    dates = ["2018-04-01", "2019-11-22", "2021-03-31", "2021-12-03"]

    def ask(date=None, start=None, end=None, provisions=()):
        return steps(dates, Plan((), (), provisions, date, start, end, ("changes",), ""))

    assert ask() == dates[1:]
    assert ask(date="2018-04-01", start="2018-04-01") == dates[1:]           # since April 2018, with no end
    assert ask(start="2019-12-01", end="2021-05-01") == ["2021-03-31"]       # December 2019 falls in the version before
    assert ask(date="2021-03-31") == ["2021-03-31"]                          # what changed in that version
    assert ask(date="2021-03-31", provisions=("s1",)) == dates[1:3]          # how a section came to read as it did


def test_a_source_names_every_version_that_prints_its_text():
    search = GraphSearch(None, Corpus(SECTIONS), None, {})
    block = search.text_block({"ref": "Test Act 2010, section 1", "title": "Title", "text": "New words", "from": "2015-01-01", "until": None})
    assert "applies from the version dated 2015-01-01 and is in the latest version. It is the same in the versions dated 2015-01-01, 2020-01-01" in block
    assert "same in" not in search.text_block({"ref": "Test Act 2010, section 1", "title": "Title", "text": "Old words", "from": "2010-01-01", "until": "2015-01-01"})


def test_the_repaired_date_filter_keeps_the_whole_period():
    dates = ["2010-07-06", "2013-04-25", "2018-04-01", "2020-01-31"]
    corpus = Corpus([text("1", d, d) for d in dates])
    place = next(iter(corpus.parts))

    def ask(date=None, start=None, end=None, needs=("text",)):
        return period(corpus, place, Plan((), (), (), date, start, end, needs, ""))

    assert ask(date="2014-01-01") == {"2013-04-25"}
    assert ask(date="2003-01-01") == set()                                              # older than anything the library holds
    assert ask(start="2003-01-01", needs=("versions",)) == set(dates)                   # "since 2003" reaches back before the first
    assert ask(start="2014-01-01", end="2019-01-01") == {"2013-04-25", "2018-04-01"}    # not only the two ends
    assert ask(date="2018-04-01", start="2018-04-01", needs=("changes",)) == set(dates[1:])
    assert ask(date="2018-04-01", needs=("changes",)) == {"2013-04-25", "2018-04-01"}   # what it replaced is needed too
    assert ask(end="2015-01-01") == set(dates[:2])
    assert ask() == {"2020-01-31"} and ask(needs=("versions",)) is None
