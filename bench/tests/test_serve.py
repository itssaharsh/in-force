from inforce.serve import PER_HOUR, too_many


def test_ten_questions_an_hour_each():
    assert [too_many("a", 0.0 + i) for i in range(PER_HOUR)] == [False] * PER_HOUR
    assert too_many("a", 60.0)
    assert not too_many("b", 60.0)
    assert not too_many("a", 3601.0)      # the first question is now over an hour old
