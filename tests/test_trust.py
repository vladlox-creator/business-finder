import pytest

from business_finder import trust
from business_finder.check import CONFIRMED
from business_finder.links import google_maps_link
from business_finder.score import lead

FOUND, MISSING = {"id": "7", "checked": "2026-05-03"}, {"other": "Pizza Palace"}


@pytest.mark.parametrize("changes, level, reason", [
    ({}, "", ""),  # a list from an older version
    ({"on_both_maps": True, "edited": "2025-04-01"}, trust.PROBABLY, "Two map sources know it, last edited in 2025"),
    ({"on_both_maps": False}, trust.UNSURE, "Only one map source knows it"),
    ({"on_both_maps": False, "phone_status": CONFIRMED}, trust.PROBABLY, "Its own website shows the same phone"),
    ({"on_both_maps": False, "register": FOUND}, trust.OPEN,
     "It is in the official UK food register, and the last inspection was in May 2026"),
    ({"register": {"id": "7", "checked": ""}}, trust.OPEN, "It is in the official UK food register"),
    ({"on_both_maps": True, "register": MISSING, "kind": "cafe"}, trust.UNSURE,
     "The official UK food register has Pizza Palace at this address"),
    ({"on_both_maps": True, "register": {"other": ""}, "kind": "cafe"}, trust.UNSURE,
     "It is not in the official UK food register"),
    ({"on_both_maps": True, "register": MISSING, "kind": "hotel"}, trust.PROBABLY, "Two map sources know it"),
    ({"on_both_maps": False, "address_status": CONFIRMED}, trust.OPEN, "Its own website shows the same address"),
    ({"register": {"other": ""}, "kind": "cafe", "address_status": CONFIRMED}, trust.PROBABLY,
     "Its own website shows the same address, but it is not in the official UK food register"),
    ({"register": MISSING, "kind": "cafe", "address_status": CONFIRMED}, trust.UNSURE,  # an old website
     "The official UK food register has Pizza Palace at this address"),
    ({"register": FOUND, "closed": True}, "", ""),
])
def test_how_sure_it_is(place, changes, level, reason):
    assert trust.trust(place(**changes)) == (level, reason)


def test_a_business_that_may_be_closed_is_not_ready_to_contact(place):
    here = place(website_check="no website known")
    assert lead({**here, "on_both_maps": True}) == "ready"
    assert lead({**here, "on_both_maps": False}) == "not sure"
    assert lead({**here, "on_both_maps": False, "chain": True}) == "skipped"


@pytest.mark.parametrize("name, other, same", [
    ("Mum's Daily", "Mums Daily Indian Restaurant", True),
    ("Cafe #9", "Cafe No. 9", True),
    ("Daff", "Daffodil", True),
    ("The Leeds Cafe", "Leeds Restaurant", False),  # only the city and general words
    ("Sushi Bar", "Al Madina Mandi", False),
])
def test_the_name_at_the_same_address(name, other, same):
    assert trust.is_same_name(name, other, "Leeds") is same


def test_reading_the_official_list(place, monkeypatch):
    asked = []

    def entry(number, **changes):
        return {"FHRSID": number, "BusinessName": "Smile Cafe", "AddressLine1": "5 High Street", "AddressLine2": None,
                "AddressLine3": "Leeds", "RatingDate": "1901-01-01T00:00:00",
                "geocode": {"latitude": "53.8", "longitude": "-1.5"}, **changes}

    class Answer:
        def __init__(self, entries):
            self.entries = entries

        def raise_for_status(self):
            pass

        def json(self):
            return {"establishments": self.entries}

    def get(url, params, **kwargs):
        asked.append(params)
        first = params["businessTypeId"] == 1 and params["pageNumber"] == 1
        return Answer([entry(1), entry(2, geocode={"latitude": None, "longitude": None})] if first else [])
    monkeypatch.setattr(trust.api, "get", get)
    monkeypatch.setattr(trust, "PAGE", 2)
    [found] = trust.read_register([place(latitude=53.8, longitude=-1.5), place(latitude=53.9, longitude=-1.5)])
    assert (found["id"], found["address"], found["checked"]) == ("1", "5 High Street, Leeds", "")
    assert len(asked) == len(trust.TYPES) + 1  # a full page means that there can be one more
    assert asked[0]["maxDistanceLimit"] == 4  # 5.5 km around the middle


def test_google_maps(place):
    link = google_maps_link(place(address="", nearest_address="Main Street 2"))
    assert link == "https://www.google.com/maps/search/?api=1&query=Smile+Dental+Main+Street+2+Berlin"
