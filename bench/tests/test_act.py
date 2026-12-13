from bench.whole import BY
from inforce.act import amending, blocks, notes

KNOWN = ["Finance Act 2026", "Finance Act 2003", "Equality Act 2010", "Equality Act 2010 (Amendment) Regulations 2023"]
HELD = {"Finance Act 2003", "Equality Act 2010"}


def test_the_amending_act_is_not_the_act_asked_about():
    assert amending("What did the Finance Act 2026 change in the Equality Act 2010?", KNOWN, HELD) == "Finance Act 2026"
    assert amending("What did FA 2026 change?", KNOWN, HELD) == "Finance Act 2026"
    assert amending("What did the Equality Act 2010 (Amendment) Regulations 2023 do?", KNOWN, HELD) == "Equality Act 2010 (Amendment) Regulations 2023"
    assert amending("What did section 9 of the Finance Act 2003 say in 2019?", KNOWN, HELD) is None


def test_a_note_printed_again_in_a_later_wording_is_one_change():
    found = [("2015-01-01", "2014-07-17", "inserted"), ("2018-01-01", "2014-07-17", "inserted again"), ("2018-01-01", "2017-04-06", "words added"), ("2018-01-01", None, "unclear")]
    assert [(n["date"], n["detail"]) for n in notes(found)] == [("2014-07-17", "inserted"), ("2017-04-06", "words added")]


def test_the_list_names_every_change_and_shows_both_texts():
    row = {"name": "Test Act 2010, section 1", "notes": [{"date": "2026-04-06", "detail": "limit raised", "shown": "2026-04-06"}], "new": False, "held": True,
           "wordings": [{"title": "Limit", "text": "Limit\n£30 million"}, {"title": "Limit", "text": "Limit\n£120 million"}]}
    whole, change = blocks("Finance Act 2026", [row])
    assert "section 1: Limit. From 2026-04-06: limit raised" in whole
    assert "Before:\n£30 million\nAfter:\n£120 million" in change


def test_the_note_names_the_act_that_made_the_change():
    assert BY.search("[F1] Words in s. 5 omitted (1.4.2014) by virtue of The Enterprise and Regulatory Reform Act 2013 (Competition) Order 2014 (S.I. 2014/892), art. 1")[1] == "The Enterprise and Regulatory Reform Act 2013 (Competition) Order 2014"
    assert BY.search("[F2] S. 9 substituted (6.4.2026) by Finance Act 2026 (c. 11), s. 13")[1] == "Finance Act 2026"
