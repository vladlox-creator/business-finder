import threading

import pytest

from business_finder import guess
from business_finder.check import CONFIRMED, DIFFERENT


@pytest.fixture
def web(monkeypatch):
    """The names that exist, and what their websites say about the phone number."""
    names, opened = {}, []

    def visit(website, places):
        opened.append(website)
        return [{"phone_status": names[website.removeprefix("http://")], "address_status": ""}]

    monkeypatch.setattr(guess, "exists", lambda host: host in names)
    monkeypatch.setattr(guess, "visit", visit)
    return names, opened


@pytest.mark.parametrize(
    "name, city, country, first",
    [
        ("Dragon Peak", "Galway", "ie", ["dragonpeak.ie", "dragonpeak.com", "dragon-peak.ie"]),
        ("Café Müller", "Graz", "at", ["cafemueller.at", "cafemueller.com", "cafe-mueller.at"]),
        ("Joe's", "Leeds", "gb", ["joes.co.uk", "joes.com", "joesleeds.co.uk"]),
    ],
)
def test_likely_names(name, city, country, first):
    assert guess.addresses(name, city, country)[:3] == first


@pytest.mark.parametrize("name", ["Restaurant", "茶"])
def test_names_that_say_nothing(name):
    assert guess.addresses(name, "Graz", "at") == []


def test_only_a_website_with_a_proof_counts(place, web):
    names, opened = web
    here = place(name="Dragon Peak", city="Galway", country="ie", website="")
    assert guess.find_website(here) is None
    names["dragonpeak.ie"] = DIFFERENT
    assert guess.find_website(here) is None
    names["dragon-peak.com"] = CONFIRMED
    assert guess.find_website(here)[0] == "http://dragon-peak.com"
    assert opened == ["http://dragonpeak.ie", "http://dragonpeak.ie", "http://dragon-peak.com"]


def test_it_does_not_try_forever(place, web):
    names, opened = web
    here = place(name="Dragon Peak", city="Galway", country="ie", website="")
    names.update(dict.fromkeys(guess.addresses("Dragon Peak", "Galway", "ie"), DIFFERENT))
    assert guess.find_website(here) is None
    assert len(opened) == guess.TRIES


def test_without_a_phone_and_a_house_number_there_is_no_proof(place):
    assert guess.can_be_proved(place(phone="", address="Main Street 1"))
    assert guess.can_be_proved(place(address=""))
    assert not guess.can_be_proved(place(phone="", address="Main Street"))
    assert not guess.can_be_proved(place(chain=True))


def test_news_every_second(place, monkeypatch):
    """Also if nothing is found yet, so the search can be stopped."""
    ready = threading.Event()
    monkeypatch.setattr(guess, "find_website", lambda here: ready.wait(10) and None)
    found = guess.find_all([place()])
    assert next(found) is None
    ready.set()
    assert next(one for one in found if one) == (place(), None)
