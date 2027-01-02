import pytest

from business_finder import places
from business_finder.overture import (
    CATEGORIES,
    GROUPS,
    is_inside,
    is_own_name,
    make_row,
    merge,
    newest_release,
)
from business_finder.places import KINDS, border

SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
LAKE = [(4, 4), (6, 4), (6, 6), (4, 6), (4, 4)]


@pytest.mark.parametrize(
    "east, north, inside", [(1, 1, True), (5, 5, False), (11, 5, False), (-1, 5, False)]
)
def test_a_border_with_a_hole(east, north, inside):
    assert is_inside(east, north, [SQUARE, LAKE]) is inside


def test_a_city_without_a_border_is_a_circle():
    [ring] = border("around:10000,44.8,20.46")
    assert is_inside(20.46, 44.8, [ring])
    assert is_inside(20.46, 44.88, [ring])
    assert not is_inside(20.46, 44.95, [ring])


@pytest.mark.parametrize(
    "where, asked, shape, rings",
    [
        ("area:3600000007", "R7", {"type": "Polygon", "coordinates": [SQUARE, LAKE]}, 2),
        (
            "area:2400000007",
            "W7",
            {"type": "MultiPolygon", "coordinates": [[SQUARE, LAKE], [SQUARE]]},
            3,
        ),
    ],
)
def test_the_border_of_a_city(monkeypatch, where, asked, shape, rings):
    class Answer:
        def json(self):
            return [{"geojson": shape}]

        def raise_for_status(self):
            pass

    def get(url, params, timeout):
        assert (url.rsplit("/")[-1], params["osm_ids"]) == ("lookup", asked)
        return Answer()

    monkeypatch.setattr(places.api, "get", get)
    assert len(border(where)) == rings


def overture_place(**changes):
    fields = {
        "id": "abc",
        "name": "Smile  Dental",
        "address": "Main St. 1",
        "postcode": None,
        "town": None,
        "phones": ["+254 30 123456"],
        "websites": ["smile.example"],
        "emails": ["info@smile.example"],
        "longitude": 13.4001,
        "latitude": 52.5001,
        "company": "meta",
        "license": "CDLA-Permissive-2.0",
        "confidence": 0.9,
        "sure": True,
        "socials": ["https://www.facebook.com/smile"],
    }
    return make_row(tuple({**fields, **changes}.values()), "Berlin")


def test_a_row_from_overture():
    row = overture_place()
    assert (row["name"], row["city"], row["website"]) == (
        "Smile Dental",
        "Berlin",
        "https://smile.example",
    )
    assert row["source"] == "Overture Maps (meta), CDLA-Permissive-2.0"
    assert overture_place(phones=None, websites=None, emails=None, address=None)["phone"] == ""


def test_both_sources_become_one_list(place):
    here = place(phone="030 123456", website="", latitude=52.5, longitude=13.4)
    [one] = merge([here], [overture_place(phones=["+49 30 123456"])])
    assert one["website"] == "https://smile.example"  # an empty cell is filled...
    assert one["address"] == "Main Street 1"  # ...and nothing is changed
    assert (
        one["source"]
        == "OpenStreetMap contributors, ODbL + Overture Maps (meta), CDLA-Permissive-2.0"
    )
    assert here["website"] == ""


def test_a_wrong_point_on_the_map_does_not_make_two_businesses(place):
    here = place(phone="030 123456", address="Ringstraße 37")
    assert (
        len(
            merge(
                [here],
                [overture_place(phones=["+49 30 123456"], address="Ringstraße 37", latitude=52.6)],
            )
        )
        == 1
    )


def test_other_businesses_stay_apart(place):
    here = place(name="Green Door", phone="", website="https://facebook.com/smile")
    far = overture_place(id="far", latitude=52.6, address="Hill Road 5", websites=["other.example"])
    social = overture_place(id="social", phones=[], websites=["facebook.com/other"])
    nearly_same = overture_place(id="again", websites=[], phones=["+254 30 123456"])
    assert len(merge([here], [overture_place(), far, social, nearly_same])) == 4


@pytest.mark.parametrize(
    "name, other, changes, same",
    [
        ("Stein", "Hotel Stein", {}, True),
        ("Schöne Aussicht", "Hotel Restaurant Schone Aussicht", {}, True),
        ("Leonardo", "Leonardo Hotel Salzburg City Center", {}, True),
        (
            "Hotel am Dom",
            "Boutiquehotel am Dom",
            {"latitude": 52.502, "address": "Main Street 1"},
            True,
        ),
        (
            "Hotel am Dom",
            "Boutiquehotel am Dom",
            {"latitude": 52.502},
            False,
        ),  # 200 meters away in another street
        (
            "Hotel am Dom",
            "Boutiquehotel am Dom",
            {"latitude": 52.51, "address": "Main Street 1"},
            False,
        ),
        ("Stein", "Stein Lounge", {}, False),
        ("Hotel Restaurant", "The Restaurant Salzburg", {}, False),  # only general words
        ("Hotel Stein", "Restaurant Stein", {}, False),
        ("Hotel Restaurant Stein", "Restaurant Stein", {}, False),
        ("Hotel Restaurant Stein", "Stein", {}, True),
        ("Stein", "Restaurant Stein", {"phones": ["+43 662 999999"]}, False),
        ("Stein", "Restaurant Stein", {"websites": ["steinlounge.example"]}, False),
    ],
)
def test_nearly_the_same_name(place, name, other, changes, same):
    here = place(
        name=name,
        phone="+43 662 111111" if "phones" in changes else "",
        website="https://stein.example" if "websites" in changes else "",
    )
    there = overture_place(name=other, **{"address": "Side Street 5", "phones": None, **changes})
    assert (len(merge([here], [there], "Salzburg")) == 1) is same


def test_two_with_nearly_the_same_name(place):
    """Nobody can say which of the two it is."""
    here = [
        place(id=name, name=name, phone="", website="")
        for name in ("Hotel Stein", "Restaurant Stein")
    ]
    assert len(merge(here, [overture_place(name="Stein")], "Salzburg")) == 3


def test_the_newest_release(monkeypatch):
    class Answer:
        text = "<Prefix>release/2026-11-18.0/</Prefix><Prefix>release/2026-12-16.0/</Prefix><Prefix>release/</Prefix>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(places.api, "get", lambda *args, **kwargs: Answer())
    assert newest_release() == "2026-12-16.0"
    Answer.text = ""
    with pytest.raises(ValueError):
        newest_release()


def test_every_kind_has_a_name_in_overture():
    assert CATEGORIES.keys() == KINDS.keys()


@pytest.mark.parametrize(
    "name, website, own",
    [
        ("Hotel Stein", "https://www.hotel-stein-graz.at/de", True),
        ("Stein", "http://stein.wixsite.com/home", True),
        ("Café Müller 96", "https://cafemuller96.co.uk", True),
        ("Gasthaus Stein", "http://www.stein-oberkrainer.at", False),  # a band
        ("Arc", "http://www.arcsounds.co.uk", False),
        ("Meet me there", "http://www.africanrestaurantlee.at", False),
    ],
)
def test_the_name_in_the_address(place, name, website, own):
    assert is_own_name(website, place(name=name, city="Graz", address="Main Street 1")) is own


def test_a_website_from_overture_is_unsure(place):
    more = place(id="overture/1", website="https://smile.example", unsure_website=True)
    [filled] = merge([place(website="")], [more])
    assert filled["website"] and filled["unsure_website"]
    [same] = merge([place()], [more])
    assert not same.get("unsure_website")  # the map says it too


@pytest.mark.parametrize(
    "name, other, changes, same",
    [
        ("Lokal Müller", "Lokal Mueller", {}, True),
        ("Cafe Fontana", "Caffe Fontana", {}, True),
        ("Sangria", "Sangria Tapas Restaurante", {"address": "Main Street 1"}, True),
        ("Sangria", "Sangria Tapas Restaurante", {"address": "Side Street 5"}, False),
        ("La Brasa", "L'Argada", {"address": "Main Street 1"}, False),
    ],
)
def test_names_that_are_written_in_another_way(place, name, other, changes, same):
    here = place(name=name, phone="", website="")
    [filled, *_] = merge([here], [overture_place(name=other, **changes)], "Galway")
    assert bool(filled["website"]) is same


def test_a_doubtful_row_only_fills_gaps(place):
    """The bakery of Overture can be our cafe.

    But a row that is not sure never becomes a new business.
    """
    here = place(name="Smile Dental", phone="", website="")
    doubtful = overture_place(confidence=0.4, sure=False)
    assert merge([here], [doubtful])[0]["website"]
    assert len(merge([], [doubtful])) == 0
    bar = overture_place(
        name="Gourmet Bar", phones=["+49 30 123456"], websites=["bar.example"], sure=False
    )
    [hotel] = merge([place(name="Novotel", website="", phone="030 123456")], [bar])
    assert not hotel["website"]  # the same phone, but the website of the bar


def test_the_old_and_the_new_phone_number(place):
    here = place(name="Zvezda", phone="+49 30 111111", website="")
    assert merge([here], [overture_place(name="Zvezda", phones=["+49 30 999999"])])[0]["website"]
    assert not merge([here], [overture_place(name="Hotel Zvezda", phones=["+49 30 999999"])])[0][
        "website"
    ]


def test_a_real_website_is_better_than_facebook(place):
    here = place(name="Zvezda", phone="", website="https://facebook.com/zvezda")
    rows = [
        overture_place(name="Zvezda", phones=[], websites=["instagram.com/zvezda"], confidence=1),
        overture_place(name="Zvezda", phones=[], websites=["zvezda.example"], confidence=0.5),
    ]
    assert merge([here], rows)[0]["website"] == "https://zvezda.example"


def test_every_kind_has_a_group():
    assert {kind for kinds in GROUPS.values() for kind in kinds} == KINDS.keys()
