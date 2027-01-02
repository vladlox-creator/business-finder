import pytest

from business_finder.grade import FIXES, PARTS, average, built_with, grade
from business_finder.score import PROBLEMS

GOOD = {"phone": True, "writing": True}


def test_every_problem_of_a_website_counts():
    assert set(PROBLEMS) - {"no way to write, call or book"} <= set(FIXES)
    assert sum(weight for weight, _ in PARTS.values()) == 100


@pytest.mark.parametrize(
    "changes, letter, score, first",
    [
        ({}, "A", 100, None),
        ({"old_version": True}, "A", 95, "The program behind the website is old"),
        ({"shows": {"phone": False, "writing": True}}, "B", 85, "The phone number is missing"),
        ({"website_problems": "no version for phones"}, "B", 78, "It does not fit on a phone"),
        (
            {
                "website_problems": "no version for phones; no secure connection",
                "shows": {"phone": False, "writing": False},
            },
            "F",
            30,
            "It does not fit on a phone",
        ),
        ({"website_check": "gone"}, "F", 0, "The website is gone"),
        ({"website_check": "only on another platform"}, "F", 0, "There is no website of its own"),
    ],
)
def test_the_grade(place, changes, letter, score, first):
    mark = grade(place(**{"shows": GOOD, **changes}))
    assert (mark["letter"], mark["score"]) == (letter, score)
    assert (mark["fixes"][0][0] if mark["fixes"] else None) == first


@pytest.mark.parametrize(
    "changes",
    [
        {"website_check": "no website known", "website_points": ""},
        {"website_check": "could not check", "website_points": "", "shows": GOOD},
        {},  # checked by an older version, which did not look for all of it
    ],
)
def test_without_a_website_nobody_can_say_it(place, changes):
    assert grade(place(**changes)) is None


def test_the_others(place):
    good, gone = place(shows=GOOD), place(website_check="gone")
    assert average([good, gone, place()]) == {
        "all": 50, "Website": 50, "Contact": 50, "Search engines": 50,
    }  # fmt: skip
    assert average([place()]) == {}


def test_built_with(place):
    assert built_with(place(builder="WordPress", version="5.8")) == "WordPress 5.8"
    assert built_with(place(builder="Wix", version="")) == "Wix"
    assert built_with(place()) == ""
