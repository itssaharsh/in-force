"""The parser decides what every method can read, so its numbering is checked against the Acts' own amendment notes."""
import re
from pathlib import Path

import pytest

from bench.harness.corpus import clean, load, renumber, split_heading

ROOT = Path(__file__).parents[1] / "data" / "corpus"


@pytest.mark.parametrize("raw, number, title", [
    ("17ATransfers based on adequacy", "17A", "Transfers based on adequacy"),
    ("690PAYE: mobile UK-resident employees", "690", "PAYE: mobile UK-resident employees"),
    ("139A Equal pay audits", "139A", "Equal pay audits"),
    ("554Z12Relevant step taken", "554Z12", "Relevant step taken"),
    ('[[F15](#commentary-key-72 "View the commentary text for this item")19AIndirect discrimination', "19A", "Indirect discrimination"),
])
def test_heading(raw, number, title):
    assert split_heading(clean(raw)) == (number, title)


def test_marker_does_not_fuse_with_amount():
    raw = 'within [[F1](#commentary-key-1 "View the commentary text for this item")4 years] after'
    assert clean(raw) == "within [[F1] 4 years] after"


def test_territorial_mark_after_number():
    assert clean("3U.K.In section 11AA(1) of the Act") == "3 In section 11AA(1) of the Act"


def test_notes_are_numbered_within_a_provision():
    assert renumber("[[F31] 4 years] or [F30] x\n[F31] Words substituted") == "[[F1] 4 years] or [F2] x\n[F1] Words substituted"
    assert clean('I1[S. 18](/id/ukpga/2003/14/section/18 "Go to S. 18") wholly in force') == "[I1] S. 18 wholly in force"


@pytest.fixture(scope="module")
def provisions():
    if not ROOT.exists():
        pytest.skip("run `make data` first")
    return load(ROOT)


def test_one_record_per_provision_and_date(provisions):
    keys = [(p.key, p.version) for p in provisions]
    assert len(keys) == len(set(keys)) == 8406


def test_text_not_yet_in_force_says_when_it_starts(provisions):
    """"Valid from 01/10/2010" above a Chapter covers its sections, and one above a section covers that section only."""
    part = {p.number: p.starts for p in provisions if p.place == "Equality Act 2010, Part 5" and p.version == "2010-07-06"}
    assert part["40"] == "2010-10-01" and part["78"] == "2016-08-22" and part["61"] == ""
    assert not [p for p in provisions if "Valid from" in p.text]
    assert all(p.starts > p.version for p in provisions if p.starts)


def test_inserted_schedule_paragraphs_stand_alone(provisions):
    assert {"1", "1A", "1B", "2"} <= {p.number for p in provisions if p.place == "Finance Act 2003, Schedule 10 Part 1" and p.version == "2019-02-12"}


def test_quoted_sections_stay_inside_the_provision_that_inserts_them(provisions):
    """Finance Act 2003 Part 1 inserts sections 17 to 20C into another Act. They are not sections of this one."""
    assert not [p for p in provisions if p.place == "Finance Act 2003, Part 1" and p.number in ("18", "19", "20")]
    assert len({(p.ref, p.place) for p in provisions}) == len({p.ref for p in provisions})


def test_numbering_agrees_with_amendment_notes(provisions):
    """'[F2] S. 40A inserted ...' must sit under section 40A. Notes naming a range ('Ss. 74A, 74B') are the known misses."""
    same = other = 0
    for p in provisions:
        unit = r"Sch\. \w+ paras?\." if p.part.startswith("schedule") else r"[Ss]s?\."
        for found in re.findall(rf"^\[F\d+\] (?:Words? in |Entry in |Heading of |Sum in )?{unit} (\d+[A-Z]*\d*[A-Z]*)", p.text, re.M):
            same, other = same + (found == p.number), other + (found != p.number)
    assert same / (same + other) > 0.95
