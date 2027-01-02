from datetime import date

import pytest

from business_finder import trust
from business_finder.check import CONFIRMED
from business_finder.links import google_maps_link
from business_finder.registers import entry
from business_finder.score import explain, lead

FOUND = {"id": "7", "checked": "2026-05-03", "closed": "", "no_ads": False}
CLOSED, MISSING = {**FOUND, "closed": "2025-01-01"}, {"other": "Pizza Palace"}


@pytest.mark.parametrize(
    "changes, level, reason",
    [
        ({}, "", ""),  # a list from an older version
        (
            {"on_both_maps": True, "edited": "2025-04-01"},
            trust.PROBABLY,
            "Two map sources know it, last edited in 2025",
        ),
        ({"on_both_maps": False}, trust.UNSURE, "Only one map source knows it"),
        (
            {"on_both_maps": False, "edited": f"{date.today().year - 2}-04-01"},
            trust.PROBABLY,
            f"Only one map source knows it, but with contact details, last edited in {date.today().year - 2}",
        ),
        (
            {"on_both_maps": False, "edited": "2019-04-01"},
            trust.UNSURE,
            "Only one map source knows it, last edited in 2019",
        ),
        (
            {"on_both_maps": False, "edited": str(date.today()), "phone": "", "website": ""},
            trust.UNSURE,
            f"Only one map source knows it, last edited in {date.today().year}",
        ),
        (
            {"on_both_maps": False, "phone_status": CONFIRMED},
            trust.PROBABLY,
            "Its own website shows the same phone",
        ),
        (
            {"on_both_maps": False, "register": FOUND},
            trust.OPEN,
            "It is in the official UK food register, and the last inspection was in May 2026",
        ),
        (
            {"register": {**FOUND, "checked": ""}},
            trust.OPEN,
            "It is in the official UK food register",
        ),
        (
            {"on_both_maps": True, "register": MISSING, "kind": "cafe"},
            trust.UNSURE,
            "The official UK food register has Pizza Palace at this address",
        ),
        (
            {"on_both_maps": True, "register": {"other": ""}, "kind": "cafe"},
            trust.UNSURE,
            "It is not in the official UK food register",
        ),
        (
            {"on_both_maps": True, "register": MISSING, "kind": "hotel"},
            trust.PROBABLY,
            "Two map sources know it",
        ),
        (
            {"on_both_maps": False, "address_status": CONFIRMED},
            trust.OPEN,
            "Its own website shows the same address",
        ),
        (
            {"register": {"other": ""}, "kind": "cafe", "address_status": CONFIRMED},
            trust.PROBABLY,
            "Its own website shows the same address, but it is not in the official UK food register",
        ),
        (
            {"register": MISSING, "kind": "cafe", "address_status": CONFIRMED},
            trust.UNSURE,  # an old website
            "The official UK food register has Pizza Palace at this address",
        ),
        ({"register": FOUND, "closed": True}, "", ""),
        (
            {"on_both_maps": True, "register": CLOSED, "country": "fr"},
            trust.UNSURE,
            "The French company register says that it closed in January 2025",
        ),
        (
            {"on_both_maps": True, "register": CLOSED, "country": "fr", "edited": "2026-12-23"},
            trust.PROBABLY,
            "Two map sources know it, last edited in 2026",
        ),  # a new owner has a new number
        (
            {"on_both_maps": True, "register": {**CLOSED, "closed": "unknown"}, "country": "fr"},
            trust.PROBABLY,
            "Two map sources know it",
        ),
        (
            {"register": CLOSED, "country": "fr", "address_status": CONFIRMED},
            trust.PROBABLY,
            "Its own website shows the same address, but the French company register says that it closed in January 2025",
        ),
        (
            {"on_both_maps": True, "register": MISSING, "kind": "cafe", "country": "dk"},
            trust.PROBABLY,
            "Two map sources know it",
        ),  # only the UK list is complete enough to doubt what is missing
    ],
)
def test_how_sure_it_is(place, changes, level, reason):
    assert trust.trust(place(**changes)) == (level, reason)


def test_a_business_that_may_be_closed_is_not_ready_to_contact(place):
    here = place(website_check="no website known")
    assert lead({**here, "on_both_maps": True}) == "ready"
    assert lead({**here, "on_both_maps": False}) == "not sure"
    assert lead({**here, "on_both_maps": False, "chain": True}) == "skipped"


@pytest.mark.parametrize(
    "name, other, same",
    [
        ("Mum's Daily", "Mums Daily Indian Restaurant", True),
        ("Cafe #9", "Cafe No. 9", True),
        ("Daff", "Daffodil", True),
        ("The Leeds Cafe", "Leeds Restaurant", False),  # only the city and general words
        ("Sushi Bar", "Al Madina Mandi", False),
        ("Burger Shack", "The Burger Concept", False),  # a new owner, and the same kind of food
        ("Bishy Fish", "Fishy House", False),
        ("Bouche B", "B.T.V", False),
        ("New Empire Chinese Takeaway", "New Empire Take Away", True),
        ("Indian Street Food", "Street Food of India", True),  # two such words
    ],
)
def test_the_name_at_the_same_address(name, other, same):
    assert trust.is_same_name(name, other, "Leeds") is same


def test_google_maps(place):
    link = google_maps_link(place(address="", nearest_address="Main Street 2"))
    assert (
        link == "https://www.google.com/maps/search/?api=1&query=Smile+Dental+Main+Street+2+Berlin"
    )


def test_no_advertising(place):
    """4 in 10 food businesses in the Danish register ask for this."""
    here = place(
        website_check="no website known",
        on_both_maps=True,
        country="dk",
        register={**FOUND, "no_ads": True},
    )
    assert lead(here) == "skipped" and explain(here)[1] == "Wants no advertising"
    assert trust.trust(here)[0] == trust.OPEN


@pytest.mark.parametrize(
    "name, address, postcode, found",
    [
        ("KJ Minh", "Ny Banegårdsgade 53", "8000", True),
        ("KJ Minh", "", "8000", True),  # the same name and postcode
        ("KJ Minh", "", "", False),  # there can be another one in the city
        ("Minh Restaurant", "Ny Banegårdsgade 53", "", True),
        ("Minh Restaurant", "Ny Banegårdsgade 5", "", False),
        ("Sushi Bar", "Ny Banegårdsgade 53", "8000", False),
    ],
)
def test_a_list_without_positions(place, name, address, postcode, found):
    here = place(name=name, address=address, postcode=postcode, city="Aarhus")
    line = entry("1", ["KJ Minh"], "Ny Banegårdsgade 53, st", postcode="8000", town="Aarhus C")
    trust.look_up([here], [line], "Aarhus")
    assert ("id" in here["register"]) is found


@pytest.mark.parametrize(
    "name, meters, found",
    [
        ("Stein Lounge", 100, True),  # nearly the same name, and close
        ("Stein Lounge", 200, False),
        ("Stein", 200, True),
        ("Stein", 400, False),
    ],
)
def test_how_far_away_it_can_be(place, name, meters, found):
    here = place(name=name, address="", latitude=52.5 + meters / 111_000)
    trust.look_up([here], [entry("1", ["Stein"], "High Street 9", 52.5, 13.4)], "Berlin")
    assert ("id" in here["register"]) is found


def test_an_entry_without_a_name(place):
    here = place(name="!!!")
    trust.look_up([here], [entry("1", [None, "***"], None, 52.5, 13.4)], "Berlin")
    assert here["register"] == {"other": ""}


def test_a_day_that_does_not_exist(place):
    """It must not break the whole page."""
    here = place(register={**FOUND, "checked": "2026-13-45"})
    assert trust.trust(here) == (trust.OPEN, "It is in the official UK food register")
    here = place(register={**FOUND, "closed": "2026-99-01"}, country="fr", on_both_maps=True)
    assert trust.trust(here)[0] == trust.PROBABLY
