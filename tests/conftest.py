import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))  # the modules live one folder up


@pytest.fixture
def place():
    """Make a row, change only what the test needs."""

    def make(**changes):
        return {
            "id": "node/1",
            "name": "Smile Dental",
            "address": "Main Street 1",
            "postcode": "10115",
            "city": "Berlin",
            "phone": "+49 30 123456",
            "email": "",
            "kind": "dentist",
            "remarks": "",
            "address_status": "",
            "phone_status": "",
            "email_status": "",
            "checked_on": "",
            "website": "https://smile.example",
            "map_email": "",
            "opening_hours": "Mo-Fr 09:00-18:00",
            "latitude": 52.5,
            "longitude": 13.4,
            "map_link": "https://www.openstreetmap.org/node/1",
            "website_check": "no problem found",
            "website_points": 0,
            "website_problems": "",
            "website_note": "",
            "chain": False,
            "note": "",
            "source": "OpenStreetMap contributors, ODbL",
            **changes,
        }

    return make


@pytest.fixture(autouse=True)
def no_overture(monkeypatch):
    """Every search asks Overture. A test that needs it gives its own answer."""
    monkeypatch.setattr("business_finder.finder.border", lambda where: [])
    monkeypatch.setattr("business_finder.overture.find_more", lambda *args: [])


@pytest.fixture(autouse=True)
def no_guesses(monkeypatch):
    """Nobody has a website that no map knows. A test that needs one says which names exist."""
    monkeypatch.setattr("business_finder.guess.exists", lambda host: False)


@pytest.fixture(autouse=True)
def newest_wordpress(monkeypatch):
    monkeypatch.setattr("business_finder.finder.newest_wordpress", lambda: "7.2")


@pytest.fixture(autouse=True)
def no_neighbours(monkeypatch):
    """No place has another address close by. A test that needs one gives its own answer."""
    monkeypatch.setattr(
        "business_finder.finder.nearest_addresses", lambda places, country: [""] * len(places)
    )


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """A test that forgets to replace the network fails instead of visiting real sites."""

    def refuse(*args, **kwargs):
        raise AssertionError(f"a test tried to use the internet: {args[:2]}")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
