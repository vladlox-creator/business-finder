import pytest

import places
from places import clean_phone, clean_website, find_city, find_places, parse_place

NODE = {"type": "node", "id": 7, "lat": 52.5, "lon": 13.4, "tags": {
    "name": "Praxis  am Park", "addr:street": "Parkweg", "addr:housenumber": "34a", "addr:postcode": "13353",
    "contact:phone": "+49 30 1234", "website": "www.praxis.example", "email": "info@praxis.example"}}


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


def test_the_number_comes_first_in_british_addresses():
    assert parse_place(NODE, "Leeds", "gb")["address"] == "34a Parkweg"


def test_a_building_uses_its_middle_point():
    building = {"type": "way", "id": 8, "center": {"lat": 1.0, "lon": 2.0}, "tags": {"name": "Café"}}
    row = parse_place(building, "Berlin", "de")
    assert (row["latitude"], row["longitude"], row["address"]) == (1.0, 2.0, "")


def test_a_place_without_a_name_is_refused():
    with pytest.raises(ValueError):
        parse_place({"type": "node", "id": 9, "lat": 1, "lon": 2, "tags": {"amenity": "dentist"}}, "Berlin", "de")


@pytest.mark.parametrize("text, result", [
    ("+49 30 1; +49 30 2222", "+49 30 1, +49 30 2222"),
    ("+49 30 2222;+49 30 2222", "+49 30 2222"),
    ("on request", ""),
    ("", ""),
])
def test_phones(text, result):
    assert clean_phone(text) == result


@pytest.mark.parametrize("text, result", [
    ("example.com/berlin", "https://example.com/berlin"),
    ("http://example.com", "http://example.com"),
    ("https://a.example; https://b.example", "https://a.example"),
    ("none", ""),
    ("javascript:alert(1)", ""),
    ("https://[broken", ""),
    ("", ""),
])
def test_websites(text, result):
    assert clean_website(text) == result


def test_a_city_without_a_border_is_skipped(monkeypatch):
    found = [{"osm_type": "node", "osm_id": 1, "name": "Berlin", "display_name": "a point"},
             {"osm_type": "relation", "osm_id": 62422, "name": "Berlin", "display_name": "Berlin, Germany",
              "address": {"country_code": "de"}}]
    monkeypatch.setattr(places.api, "get", lambda *args, **kwargs: Answer(found))
    assert find_city("berlin") == {"name": "Berlin", "full_name": "Berlin, Germany", "area": 3600062422,
                                   "country": "de"}
    monkeypatch.setattr(places.api, "get", lambda *args, **kwargs: Answer([]))
    assert find_city("Nowhere") is None


def test_the_question_to_the_map(monkeypatch):
    asked = []

    def post(url, data, timeout):
        asked.append(data["data"])
        return Answer({"elements": [NODE]})
    monkeypatch.setattr(places.api, "post", post)
    assert find_places(5, ["amenity=dentist", "healthcare=dentist"]) == [NODE]
    assert 'area(5)->.city;(nwr["amenity"="dentist"](area.city);nwr["healthcare"="dentist"](area.city););' in asked[0]
    with pytest.raises(ValueError):
        find_places(5, ['shop"];node(1'])  # nothing else can be put into the question


def test_a_half_finished_answer_is_an_error(monkeypatch):
    answer = {"elements": [NODE], "remark": "runtime error: Query timed out"}
    monkeypatch.setattr(places.api, "post", lambda *args, **kwargs: Answer(answer))
    with pytest.raises(ValueError, match="could not finish"):
        find_places(5, ["shop=bakery"])


def test_all_kinds_have_correct_tags(monkeypatch):
    monkeypatch.setattr(places.api, "post", lambda *args, **kwargs: Answer({"elements": []}))
    for tags in places.KINDS.values():
        assert find_places(1, tags) == []
