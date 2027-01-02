"""What the program knows about a business, a city and an entry in an official list."""

from typing import Any, TypedDict

OWN_LIST = "Your own list"  # the source of a business that you already had


class Entry(TypedDict):
    """One line of an official list."""

    id: str
    names: list[str]
    address: str
    latitude: float | None  # some lists have no positions
    longitude: float | None
    postcode: str
    town: str
    checked: str  # the day of the last inspection, or ""
    closed: str  # the day when it closed, "unknown", or ""
    no_ads: bool  # it asked for no advertising


class City(TypedDict):
    name: str
    full_name: str
    known: float  # how well known it is, from 0 to 1
    country: str  # two letters: gb
    country_name: str
    latitude: float
    longitude: float
    inside: str  # how Overpass searches inside of it


class Place(TypedDict, total=False):
    """One business. It starts with what the map knows, and every step adds more."""

    # From the map, or from Overture Maps
    id: str
    name: str
    other_names: list[str]
    kind: str  # what you searched for: cafe
    address: str
    postcode: str
    city: str
    country: str  # two letters: gb
    latitude: float
    longitude: float
    phone: str  # can be several, with ", " between them
    website: str
    map_email: str
    map_facebook: str
    map_instagram: str
    opening_hours: str
    map_link: str
    source: str
    edited: str  # the day of the last change on the map
    chain: bool
    closed: bool  # the map says so
    nearest_address: str  # only if the address is missing

    # Only from Overture Maps
    confidence: float
    sure: bool
    unsure_website: bool  # it can be the website of somebody else
    on_both_maps: bool

    # What its website says
    email: str
    address_status: str  # one of the texts at the start of check.py
    phone_status: str
    email_status: str
    contact_form: str
    facebook: str  # from the website, or from the map
    instagram: str
    site_hours: str
    hours_from_website: bool
    read: bool  # the website could be read
    checked_on: str
    note: str  # why there is no email
    remarks: str
    problems: list[str]
    website_check: str
    website_points: int | str
    website_problems: str
    website_note: str
    builder: str  # WordPress, Wix...
    version: str  # only of WordPress
    old_version: bool
    booking: list[str]  # Fresha, OpenTable...
    ads: list[str]  # Google Ads, Meta Pixel...
    shows: dict[str, bool]  # if the pages show any phone, and any way to write
    found_by_name: str  # a website that no map knows
    namesake: str  # the website of another business with the same name

    # What the official list says: a part of the Entry, or who else is at this address
    register: dict[str, Any]

    # What you decided in the app
    map_website: str  # the website before you chose another one
    status: str
    note_of_mine: str
    next_contact: str


def is_own(place: Place) -> bool:
    return place.get("source") == OWN_LIST


# What one website shows, and what came out when it was compared with a business
Site = dict[str, Any]
Result = dict[str, Any]
# What the map service sends for one thing on the map
Element = dict[str, Any]
