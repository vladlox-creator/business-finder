import pytest

from business_finder.timing import about, estimate, in_words, seconds_left


def test_the_estimate_gets_better_with_time():
    assert estimate(0) == 0
    assert seconds_left(0, 100, 0) == estimate(100) == 105
    usual = seconds_left(50, 100, 40)
    assert usual == pytest.approx(65)
    assert seconds_left(50, 100, 80) > usual > seconds_left(50, 100, 20)  # slower, faster
    assert seconds_left(100, 100, 200) == 0


@pytest.mark.parametrize(
    "seconds, text",
    [
        (0, "0 s"),
        (59.6, "1 min"),
        (85, "1 min 25 s"),
        (120, "2 min"),
        (610, "10 min"),
        (5400, "1 h 30 min"),
    ],
)
def test_words(seconds, text):
    assert in_words(seconds) == text


@pytest.mark.parametrize(
    "seconds, text",
    [
        (0, "Less than a minute left"),
        (61, "About 2 min left"),
        (240, "About 4 min left"),
        (5400, "About 1 h 30 min left"),
    ],
)
def test_about(seconds, text):
    assert about(seconds) == text
