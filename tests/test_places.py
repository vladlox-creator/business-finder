import os
import subprocess
import sys
from pathlib import Path

import pytest

from business_finder import places
from business_finder.places import (
    KINDS,
    clean_phone,
    clean_website,
    fill_empty_cells,
    find_cities,
    find_places,
    is_clear,
    parse_place,
)

NODE = {
    "type": "node",
    "id": 7,
    "lat": 52.5,
    "lon": 13.4,
    "tags": {
        "name": "Praxis  am Park",
        "addr:street": "Parkweg",
        "addr:housenumber": "34a",
        "addr:postcode": "13353",
        "contact:phone": "+49 30 1234",
        "website": "www.praxis.example",
        "email": "info@praxis.example",
    },
}


class Answer:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data

    def raise_for_status(self):
        pass


def test_a_place_on_the_map_becomes_a_row():
    row = parse_place(NODE, "Berlin", "de")
    assert row["name"] == "Praxis am Park"
    assert row["address"] == "Parkweg 34a"
    assert row["city"] == "Berlin"  # the map often leaves the city out
    assert row["phone"] == "+49 30 1234"
    assert row["website"] == "https://www.praxis.example"
    assert row["map_link"] == "https://www.openstreetmap.org/node/7"


@pytest.mark.parametrize(
    "name, tags, chain",
    [
        ("Costa", {"brand": "Costa Coffee", "brand:wikidata": "Q608845"}, True),
        ("Starbucks", {"brand:wikidata": "Q37158"}, True),
        ("The Crown", {"brand": "Greene King", "brand:wikidata": "Q5564162"}, False),
        ("Kim's Cafe", {"brand": "Kim's Cafe"}, False),
        ("Kim's Cafe", {}, False),
        ("Hotel Royal", {"tourism": "hotel", "brand": "Manotel"}, True),
        ("Hotel Royal", {"tourism": "hotel", "brand": "Hotel Royal"}, False),
        ("The Crown", {"amenity": "pub", "brand": "Greene King"}, False),
    ],
)
def test_chains_on_the_map(name, tags, chain):
    assert parse_place({**NODE, "tags": {"name": name, **tags}}, "Leeds", "gb")["chain"] is chain


@pytest.mark.parametrize(
    "tags, closed",
    [
        ({"disused": "yes"}, True),
        ({"abandoned": "yes"}, True),
        ({"opening_hours": "closed"}, True),
        ({"opening_hours": 'off "renovation"'}, True),
        ({"opening_hours": "Mo-Fr 09:00-18:00; Su off"}, False),
        ({"disused": "no"}, False),
        ({}, False),
    ],
)
def test_closed_on_the_map(tags, closed):
    assert (
        parse_place({**NODE, "tags": {"name": "Kim's", **tags}}, "Leeds", "gb")["closed"] is closed
    )


@pytest.mark.parametrize(
    "first, second, closed",
    [
        (True, {"closed": False}, False),
        (True, {"closed": True}, True),
        (True, {}, True),  # Overture does not know it
        (False, {"closed": True}, False),
    ],
)
def test_one_open_row_is_enough(place, first, second, closed):
    row = place(closed=first)
    fill_empty_cells(row, place(**second))
    assert row["closed"] is closed


def test_every_source_is_named_once(place):
    row = place(phone="", email="", source="OpenStreetMap")
    fill_empty_cells(row, place(source="Overture"))
    assert row["source"] == "OpenStreetMap + Overture"
    fill_empty_cells(row, place(email="info@a.example", source="Overture"))
    assert row["source"] == "OpenStreetMap + Overture"
    fill_empty_cells(row, place(source="Somebody"))
    assert row["source"] == "OpenStreetMap + Overture"  # nothing was copied


def test_the_number_comes_first_in_british_addresses():
    assert parse_place(NODE, "Leeds", "gb")["address"] == "34a Parkweg"


def test_an_address_in_one_piece():
    japan = {**NODE, "tags": {"name": "さくら歯科", "addr:full": "東京都港区1-2-3"}}
    assert (
        parse_place(japan, "Tokyo", "jp")["name"],
        parse_place(japan, "Tokyo", "jp")["address"],
    ) == ("さくら歯科", "東京都港区1-2-3")
    japan["tags"] = {
        "name": "さくら歯科",
        "addr:quarter": "芝",
        "addr:neighbourhood": "三丁目",
        "addr:block_number": "4",
        "addr:housenumber": "5",
    }
    assert parse_place(japan, "Tokyo", "jp")["address"] == "芝 三丁目 4-5"


def test_a_building_uses_its_middle_point():
    building = {
        "type": "way",
        "id": 8,
        "center": {"lat": 1.0, "lon": 2.0},
        "tags": {"name": "Café"},
    }
    row = parse_place(building, "Berlin", "de")
    assert (row["latitude"], row["longitude"], row["address"]) == (1.0, 2.0, "")


def test_a_place_without_a_name_is_refused():
    with pytest.raises(ValueError):
        parse_place(
            {"type": "node", "id": 9, "lat": 1, "lon": 2, "tags": {"amenity": "dentist"}},
            "Berlin",
            "de",
        )


@pytest.mark.parametrize(
    "text, result",
    [
        ("+49 30 1; +49 30 2222", "+49 30 1, +49 30 2222"),
        ("+49 30 2222;+49 30 2222", "+49 30 2222"),
        ("on request", ""),
        ("", ""),
    ],
)
def test_phones(text, result):
    assert clean_phone(text) == result


@pytest.mark.parametrize(
    "text, result",
    [
        ("example.com/berlin", "https://example.com/berlin"),
        ("http://example.com", "http://example.com"),
        ("https://a.example; https://b.example", "https://a.example"),
        (
            "https://www.google.com/url?sa=t&url=https%3A%2F%2Fwww.a.example%2F&usg=x",
            "https://www.a.example/",
        ),
        ("google.co.uk/url?q=http://a.example/menu", "http://a.example/menu"),
        ("https://www.google.com/url?sa=t", ""),
        ("https://a.example/url?q=1", "https://a.example/url?q=1"),
        ("none", ""),
        ("javascript:alert(1)", ""),
        ("https://[broken", ""),
        ("", ""),
    ],
)
def test_websites(text, result):
    assert clean_website(text) == result


def result(kind, number, addresstype, known, name, lat, lon, half=0.1, country="Serbia"):
    return {
        "osm_type": kind,
        "osm_id": number,
        "addresstype": addresstype,
        "importance": known,
        "name": name,
        "display_name": f"{name}, {country}",
        "lat": str(lat),
        "lon": str(lon),
        "boundingbox": [str(lat - half), str(lat + half), str(lon - half), str(lon + half)],
        "address": {"country": country, "country_code": country[:2].lower()},
    }


def answers(monkeypatch, *lists):
    asked, left = [], list(lists)

    def get(url, params, timeout):
        asked.append(params["q"])
        return Answer(left.pop(0))

    monkeypatch.setattr(places.api, "get", get)
    return asked


def test_cities_with_the_same_name(monkeypatch):
    answers(
        monkeypatch,
        [
            result("relation", 1, "suburb", 0.9, "Paris", 48.8, 2.3, country="France"),
            result(
                "relation", 2, "city", 0.9, "Paris", 48.8, 2.3, half=0.2, country="France"
            ),  # the same, but bigger
            result("relation", 3, "state", 0.7, "Paris", 44, 2.3, country="France"),  # not a city
            result("relation", 4, "town", 0.53, "Paris", 33.6, -95.5, country="United States"),
        ],
    )
    cities = find_cities("paris")
    assert [(city["full_name"], city["inside"]) for city in cities] == [
        ("Paris, France", "area:3600000002"),
        ("Paris, United States", "area:3600000004"),
    ]
    assert is_clear(cities, "paris")


@pytest.mark.parametrize(
    "borders, chosen",
    [
        (["city", "county"], 0),  # Porto, Lisbon, Milan
        (["state", "city"], 1),  # Zurich
        (["city", "municipality"], 0),  # Lyon: the municipality has 58 towns
        (["county", "municipality"], 1),  # Oslo
        (["province"], 0),  # Istanbul
    ],
)
def test_the_city_comes_before_the_region_with_the_same_name(monkeypatch, borders, chosen):
    point = result("node", 9, "city", 0.9, "Porto", 41.1, -8.6)
    answers(
        monkeypatch,
        [point]
        + [
            result(
                "relation",
                number,
                kind,
                0.5,
                "Porto",
                41.1,
                -8.6,
                half=0.5 if kind != "city" else 0.1,
            )
            for number, kind in enumerate(borders)
        ],
    )
    [city] = find_cities("Porto")
    assert city["inside"] == f"area:{3_600_000_000 + chosen}"


def test_an_unclear_name_is_not_guessed(monkeypatch):
    answers(
        monkeypatch,
        [
            result("relation", 1, "city", 0.61, "Springfield", 39.8, -89.6, country="Illinois"),
            result("relation", 2, "city", 0.6, "Springfield", 42.1, -72.6, country="Massachusetts"),
        ],
    )
    cities = find_cities("Springfield")
    assert not is_clear(cities, "Springfield")
    assert is_clear(cities, "Springfield, Illinois")  # the full line from the list always works


def test_a_city_that_is_only_a_point_gets_the_border_around_it(monkeypatch):
    point = result("node", 1, "city", 0.78, "Belgrade", 44.8, 20.46)
    suburb = result("relation", 2, "suburb", 0.58, "Zemun", 44.84, 20.4)
    border = result("relation", 3, "county", 0.5, "City of Belgrade", 44.7, 20.4, half=0.4)
    asked = answers(monkeypatch, [point, suburb], [point, border])
    [city] = find_cities("Београд")
    assert (city["name"], city["inside"]) == ("Belgrade", "area:3600000003")
    assert asked == ["Београд", "Belgrade, Serbia"]
    answers(monkeypatch, [point], [point])
    assert find_cities("Belgrade")[0]["inside"] == "around:10000,44.8,20.46"
    answers(monkeypatch, [])
    assert find_cities("Nowhere") == []


def test_the_question_to_the_map(monkeypatch):
    asked = []

    def post(url, data, timeout):
        asked.append(data["data"])
        return Answer({"elements": [NODE]})

    monkeypatch.setattr(places.api, "post", post)
    assert find_places("area:5", ["amenity=dentist", "healthcare=dentist"]) == [NODE]
    assert (
        '(nwr["amenity"="dentist"](area:5);nwr["disused:amenity"="dentist"](area:5);'
        'nwr["healthcare"="dentist"](area:5);nwr["disused:healthcare"="dentist"](area:5););'
    ) in asked[0]
    with pytest.raises(ValueError):
        find_places("area:5", ['shop"];node(1'])  # nothing else can be put into the question


def test_a_half_finished_answer_is_an_error(monkeypatch):
    answer = {"elements": [NODE], "remark": "runtime error: Query timed out"}
    monkeypatch.setattr(places.api, "post", lambda *args, **kwargs: Answer(answer))
    with pytest.raises(ValueError, match="too big"):
        find_places("area:5", ["shop=bakery"])


def test_all_kinds_have_a_plural():
    city = {"name": "Bristol", "country_name": "United Kingdom"}
    assert [
        places.title_of(kind, city).removesuffix(" in Bristol, United Kingdom") for kind in KINDS
    ] == [
        "Bakeries",
        "Bars",
        "Beauty salons",
        "Bicycle shops",
        "Bookshops",
        "Cafes",
        "Car dealers",
        "Car repair shops",
        "Clothes shops",
        "Dentists",
        "Doctors",
        "Driving schools",
        "Electricians",
        "Estate agents",
        "Florists",
        "Gyms",
        "Hairdressers",
        "Hotels",
        "Language schools",
        "Lawyers",
        "Opticians",
        "Pharmacies",
        "Photographers",
        "Physiotherapists",
        "Plumbers",
        "Restaurants",
        "Tattoo studios",
        "Toy shops",
        "Vets",
    ]


def test_all_kinds_have_correct_tags(monkeypatch):
    monkeypatch.setattr(places.api, "post", lambda *args, **kwargs: Answer({"elements": []}))
    for tags in places.KINDS.values():
        assert find_places("area:1", tags) == []


@pytest.mark.parametrize(
    "nominatim, overpass, expected",
    [
        (
            "https://search.example/",
            "https://overpass.example/api",
            ["https://search.example", "https://overpass.example/api"],
        ),
        (
            "",
            "",
            ["https://nominatim.openstreetmap.org", "https://overpass-api.de/api/interpreter"],
        ),
    ],
)
def test_the_servers_can_be_changed_without_changing_the_program(nominatim, overpass, expected):
    answer = subprocess.run(
        [
            sys.executable,
            "-c",
            "from business_finder import places; print(places.NOMINATIM, places.OVERPASS)",
        ],
        cwd=Path(places.__file__).parents[1],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "NOMINATIM_URL": nominatim, "OVERPASS_URL": overpass},
    )
    assert answer.stdout.split() == expected


def test_both_questions_go_to_the_chosen_server(monkeypatch):
    asked = []

    def get(url, **_):
        asked.append(url)
        return Answer([{"geojson": {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [0, 0]]]}}])

    monkeypatch.setattr(places, "NOMINATIM", "https://search.example")
    monkeypatch.setattr(places.time, "sleep", lambda _: None)
    monkeypatch.setattr(places.api, "get", get)
    places.search("Berlin")
    places.border("area:3600062422")
    assert asked == ["https://search.example/search", "https://search.example/lookup"]


def house(number, east, north, street="Main Street", size=0.0001):
    corners = [
        (east, north),
        (east + size, north),
        (east + size, north + size),
        (east, north + size),
        (east, north),
    ]
    return {
        "type": "way",
        "id": number,
        "tags": {"addr:street": street, "addr:housenumber": str(number)},
        "geometry": [{"lon": x, "lat": y} for x, y in corners],
    }


@pytest.mark.parametrize(
    "latitude, country, nearest",
    [
        (52.50005, "de", "Main Street 1"),  # inside the building
        (52.50005, "gb", "1 Main Street"),
        (52.50018, "de", "Main Street 1"),  # 9 meters from its wall, and 24 from the next house
        (52.50038, "de", "Main Street 2"),
        (52.5010, "de", ""),  # too far from everything
    ],
)
def test_the_nearest_address(monkeypatch, place, latitude, country, nearest):
    nameless = {
        "type": "node",
        "id": 9,
        "lon": 13.40005,
        "lat": latitude,
        "tags": {"addr:housenumber": "9"},
    }
    asked = []

    class Answer:
        def raise_for_status(self):
            pass

        def json(self):
            return {"elements": [house(1, 13.4, 52.5), house(2, 13.4, 52.5004), nameless]}

    monkeypatch.setattr(
        places.api, "post", lambda url, **kwargs: asked.append(kwargs["data"]["data"]) or Answer()
    )
    here = place(address="", latitude=latitude, longitude=13.40005)
    assert places.nearest_addresses([here], country) == [nearest]
    assert f"(around:25,{latitude:.6f},13.400050)" in asked[0]


@pytest.mark.parametrize(
    "tags, former",
    [
        ({"disused:tourism": "hotel"}, True),
        ({"tourism": "hotel"}, False),
        ({"disused:tourism": "hotel", "tourism": "motel"}, False),  # it is still one
        ({"disused:amenity": "cafe", "tourism": "motel"}, False),
    ],
)
def test_a_former_hotel(tags, former):
    assert places.is_former({"tags": tags}, ["tourism=hotel", "tourism=motel"]) is former


def test_the_last_edit():
    """Who changed the place is not saved, only when."""
    element = {
        "type": "node",
        "id": 1,
        "timestamp": "2024-03-01T10:00:00Z",
        "tags": {"check_date": "2026-02-03"},
    }
    assert places.last_edit(element) == "2026-02-03"
    assert places.last_edit({"tags": {"check_date": "last summer"}}) == ""


@pytest.mark.parametrize("answer", [[], [{"geojson": {"type": "Point", "coordinates": [1, 2]}}]])
def test_a_city_without_a_border(monkeypatch, answer):
    monkeypatch.setattr(places.api, "get", lambda *args, **kwargs: Answer(answer))
    with pytest.raises(ValueError, match="no border"):
        places.border("area:3600000001")


@pytest.mark.parametrize("geometry", [[], [None, None]])
def test_a_house_without_a_shape(place, geometry):
    assert places.how_far(place(), {"type": "way", "geometry": geometry}) == float("inf")


@pytest.mark.parametrize(
    "tags, facebook, instagram",
    [
        ({"contact:facebook": "smile"}, "https://www.facebook.com/smile", ""),
        ({"website": "www.facebook.com/smile"}, "https://www.facebook.com/smile", ""),
        (
            {"website": "smile.example", "instagram": "@smile"},
            "",
            "https://www.instagram.com/smile",
        ),
    ],
)
def test_social_networks_on_the_map(tags, facebook, instagram):
    row = parse_place({**NODE, "tags": {"name": "Smile", **tags}}, "Berlin", "de")
    assert (row["map_facebook"], row["map_instagram"]) == (facebook, instagram)
