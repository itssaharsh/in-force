import pytest

from bench.harness.corpus import Provision
from inforce.build import connect
from inforce.extract import to_facts
from inforce.plan import day, named
from inforce.query import late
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
