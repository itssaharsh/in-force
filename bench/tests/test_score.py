from bench.harness.index import CONTEXT, Chunk, chunk, context, pieces
from bench.harness.corpus import Provision
from bench.harness.score import abstains, dates, interval, request
from inforce.structure import Corpus, changes, law


def test_dates_in_any_format():
    assert dates("6 April 2003, April 18, 2005 and 2009-07-21, 1st of May 2026") == {"2003-04-06", "2005-04-18", "2009-07-21", "2026-05-01"}


def test_abstaining():
    assert abstains("The sources do not contain this information.") and abstains("Not in the corpus.")
    assert not abstains("Section 5 applies from 6 April 2014.")


def test_judge_does_not_see_citations():
    assert "[3]" not in request("q", "g", "Four years [3], [4].")["user"]


def test_interval_is_repeatable_and_holds_the_mean():
    v = [1.0] * 60 + [0.0] * 40
    assert interval(v) == interval(v) and interval(v)[0] < 0.6 < interval(v)[1]


def p(number, version, text):
    return Provision("a", "part_1", number, "T", version, text, "Example Act 2010, Part 1")


def test_same_text_in_two_versions_is_one_chunk_with_both_dates():
    ps = [p("1", "2010-01-01", "Four years."), p("1", "2012-01-01", "Four years."), p("1", "2014-01-01", "Six years.")]
    assert [c.versions for c in chunk(ps, True)] == [("2010-01-01", "2012-01-01"), ("2014-01-01",)]
    assert len(chunk(ps, False)) == 3


def test_pieces_keep_every_word():
    text = "\n".join("word " * n for n in (10, 900, 3, 400))
    cut = pieces(text, 500)
    assert " ".join(" ".join(cut).split()) == " ".join(text.split()) and max(map(len, cut)) <= 500


def test_context_never_passes_the_shared_limit():
    assert len("\n\n".join(context(["x" * 5000] * 20))) <= CONTEXT


def test_changes_between_versions():
    old = {"s1": p("1", "v1", "[[F1] Four] years\n[F1] Word substituted by X"), "s2": p("2", "v1", "Stays"), "s3": p("3", "v1", "Goes"), "s5": p("5", "v1", "Was law")}
    new = {"s1": p("1", "v2", "[[F1] Six] years\n[F1] Word substituted by X"), "s2": p("2", "v2", "Stays\n[F1] S. 2 applied by Y"), "s4": p("4", "v2", "New"), "s5": p("5", "v2", "[F1] . . . . .\n[F1] S. 5 repealed")}
    assert changes(old, new) == {"s1": "amended", "s2": "notes only", "s4": "inserted", "s5": "repealed", "s3": "removed"}
    assert law("[[F1] Four] years\n[F1] Word substituted") == "Four years"


def test_version_in_force():
    c = Corpus([p("1", "2010-01-01", "a"), p("1", "2014-06-01", "b")])
    place = "Example Act 2010, Part 1"
    assert [c.in_force(place, d) for d in ("2009-01-01", "2012-05-05", "2014-06-01", None)] == [None, "2010-01-01", "2014-06-01", "2014-06-01"]
