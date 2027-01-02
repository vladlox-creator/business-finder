"""A second source: Overture Maps, open data about places from Meta, Microsoft, Foursquare and
others.

It fills empty cells of the businesses on the map. Its other businesses are added only if you want
them: it knows far more than OpenStreetMap in many cities, but also has more old and doubtful ones.
The data is one very big table in the cloud. DuckDB reads only the rows of one city from it.
"""

import functools
import itertools
import re
from collections.abc import Callable, Iterable, Iterator
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlsplit

import duckdb

from business_finder.check import simple_street, simplify
from business_finder.emails import is_made_of, main_domain
from business_finder.places import clean_website, fill_empty_cells, is_inside, meters
from business_finder.rows import Place
from business_finder.social import only_page
from business_finder.web import api
from business_finder.words import GENERAL_WORDS, is_directory

BUCKET = "https://overturemaps-us-west-2.s3.amazonaws.com/"
FOOD = {"bar", "bistro", "cafe", "restaurant", "restaurante", "ristorante"}
SURE = 0.7  # Overture says from 0 to 1 how sure it is that a place exists
MAYBE = 0.3  # enough if the map knows the place too

# What you type -> how Overture calls it
CATEGORIES = {
    "bakery": ["bakery"],
    "bar": ["bar"],
    "beauty salon": ["beauty_salon"],
    "bicycle shop": ["bike_store"],
    "bookshop": ["bookstore"],
    "cafe": ["cafe", "coffee_shop"],
    "car dealer": ["auto_dealer", "used_auto_dealer"],
    "car repair": ["automotive_repair"],
    "clothes shop": ["clothing_store", "fashion_boutique"],
    "dentist": ["dental_clinic"],
    "doctor": ["doctors_office"],
    "driving school": ["driving_school"],
    "electrician": ["electrician"],
    "estate agent": ["real_estate_agent"],
    "florist": ["florist"],
    "gym": ["gym"],
    "hairdresser": ["hair_salon", "barber"],
    "hotel": ["hotel", "guest_house"],
    "language school": ["language_school"],
    "lawyer": ["attorney_or_law_firm"],
    "optician": ["eyewear_store", "optometry"],
    "pharmacy": ["pharmacy"],
    "photographer": ["photography_service"],
    "physiotherapist": ["physical_therapy"],
    "plumber": ["plumbing"],
    "restaurant": ["restaurant"],
    "tattoo studio": ["tattoo_and_piercing"],
    "vet": ["veterinary_care"],
    "toy shop": ["toy_store"],
}
# The same business can have another category there: our cafe is their bakery. To fill gaps, the big
# group is enough
GROUPS = {
    "food_and_drink": ["bakery", "bar", "cafe", "restaurant"],
    "lodging": ["hotel"],
    "lifestyle_services": ["beauty salon", "hairdresser", "tattoo studio", "vet"],
    "health_care": ["dentist", "doctor", "physiotherapist", "optician"],
    "services_and_business": ["electrician", "estate agent", "lawyer", "photographer", "plumber"],
    "education": ["driving school", "language school"],
    "travel_and_transportation": ["car repair"],
    "sports_and_recreation": ["gym"],
    "shopping": [
        "bakery",
        "bicycle shop",
        "bookshop",
        "car dealer",
        "car repair",
        "clothes shop",
        "florist",
        "optician",
        "pharmacy",
        "toy shop",
    ],
}


def newest_release() -> str:
    """Return the name of the newest release, for example 2026-12-16.0.

    Old ones are deleted after some weeks.
    """
    response = api.get(
        BUCKET, params={"list-type": "2", "prefix": "release/", "delimiter": "/"}, timeout=60
    )
    response.raise_for_status()
    releases = re.findall(r"<Prefix>release/(\d{4}-\d\d-\d\d\.\d+)/</Prefix>", response.text)
    if not releases:
        raise ValueError("cannot find the Overture data")
    return max(releases)


def find_more(kind: str, rings: list[list[Any]], city: str) -> list[Place]:
    """Return the businesses inside the border as rows, like parse_place() does for OpenStreetMap.

    Rows that are not "sure" are only good enough to fill the gaps of a business that the map knows
    too.
    """
    points = [point for ring in rings for point in ring]
    west, east = min(x for x, _ in points), max(x for x, _ in points)
    south, north = min(y for _, y in points), max(y for _, y in points)
    files = (
        f"s3://overturemaps-us-west-2/release/{newest_release()}/theme=places/type=place/*.parquet"
    )
    groups = [group for group, kinds in GROUPS.items() if kind in kinds]
    try:
        with duckdb.connect() as cloud:
            cloud.execute("INSTALL httpfs; LOAD httpfs; SET s3_region = 'us-west-2'")
            found = cloud.execute(
                """
                SELECT id, names."primary", addresses[1].freeform, addresses[1].postcode, addresses[1].locality,
                       phones, websites, emails, bbox.xmin, bbox.ymin, sources[1].dataset, sources[1].license,
                       confidence, confidence >= ? AND list_has_any(taxonomy.hierarchy, ?), socials
                FROM read_parquet(?)
                WHERE bbox.xmin BETWEEN ? AND ? AND bbox.ymin BETWEEN ? AND ?
                  AND confidence >= ? AND operating_status IS DISTINCT FROM 'permanently_closed'
                  AND list_contains(?, taxonomy.hierarchy[1])""",
                [SURE, CATEGORIES[kind], files, west, east, south, north, MAYBE, groups],
            ).fetchall()
    except duckdb.Error as problem:
        raise ValueError(f"Overture did not answer: {str(problem)[:200]}") from problem
    return [
        make_row(place, city)
        for place in found
        if place[1] and is_inside(place[8], place[9], rings)
    ]


def make_row(place: tuple, city: str) -> Place:
    (
        number,
        name,
        address,
        postcode,
        town,
        phones,
        websites,
        emails,
        longitude,
        latitude,
        company,
        license_name,
        confidence,
        sure,
        socials,
    ) = place
    return {
        "id": f"overture/{number}",
        "name": " ".join(name.split()),
        "address": " ".join((address or "").split()),
        "postcode": postcode or "",
        "city": town or city,
        "phone": ", ".join(phones or []),
        "website": clean_website((websites or [""])[0]),
        "map_email": " ".join(emails or []),
        "map_facebook": only_page("facebook", socials or []),
        "map_instagram": only_page("instagram", socials or []),
        "opening_hours": "",
        "latitude": latitude,
        "longitude": longitude,
        "map_link": f"https://www.openstreetmap.org/?mlat={latitude:.6f}&mlon={longitude:.6f}#map=18/{latitude:.6f}/"
        f"{longitude:.6f}",
        "chain": False,
        "unsure_website": True,
        "on_both_maps": False,
        "confidence": confidence,
        "sure": bool(sure),
        "source": f"Overture Maps ({company}), {license_name}",
    }


def keys(place: dict[str, str] | Place) -> Iterator[str]:
    """What two rows of one business have in common: a phone number or their own website."""
    for phone in place["phone"].split(","):
        digits = re.sub(r"\D", "", phone)
        if len(digits) >= 7:
            yield digits[-8:]  # without the country code, because people write it in different ways
    host = urlsplit(place["website"]).hostname or ""
    if host and not is_directory(host):
        yield main_domain(host)


@functools.lru_cache(maxsize=50_000)
def core(name: str, city: str) -> frozenset[str]:
    """The words that make a name special.

    Hotel Stein, Stein and Stein Hotel Salzburg are all {stein}.
    """
    return frozenset(simplify(name).split()) - GENERAL_WORDS - set(simplify(city).split())


def is_own_name(website: str, place: Place) -> bool:
    """hotel-stein-graz.at and stein.wixsite.com belong to Hotel Stein in Graz.

    Stein-band.at may not.
    """
    host = (urlsplit(website).hostname or "").removeprefix("www.")
    ending = main_domain(host).partition(".")[2]
    return any(is_made_of(part, place) for part in host.removesuffix(f".{ending}").split("."))


def has_other_contacts(place: Place, other: Place) -> bool:
    """Both have a phone or both have a website, but not the same one.

    A hotel and the restaurant next door.
    """
    ours, theirs = set(keys(place)), set(keys(other))
    return any(
        mine and yours and not mine & yours
        for mine, yours in (
            ({key for key in ours if key.isdigit()}, {key for key in theirs if key.isdigit()}),
            (
                {key for key in ours if not key.isdigit()},
                {key for key in theirs if not key.isdigit()},
            ),
        )
    )


def is_hotel_and_restaurant(name: str, other: str) -> bool:
    """Restaurant Stein in the house of Hotel Stein often has its own website."""
    one, two = simplify(name), simplify(other)
    return ("hotel" in one) != ("hotel" in two) and bool(
        FOOD & set((two if "hotel" in one else one).split())
    )


def same_address(place: Place, other: Place) -> bool:
    street = simple_street(place["address"])
    return any(map(str.isdigit, street)) and street == simple_street(other["address"])


@functools.lru_cache(maxsize=50_000)
def in_one_word(name: str) -> str:
    return simplify(name).replace(" ", "")


def is_nearly_same(one: str, two: str) -> bool:
    """The quick questions come first: they take less time, and rule out most names."""
    compare = SequenceMatcher(None, one, two)
    return all(
        ratio() >= 0.88 for ratio in (compare.real_quick_ratio, compare.quick_ratio, compare.ratio)
    )


def likeness(name: str, other: str, city: str) -> int:
    """Say how similar two names are.

    3 is the same name, 2 nearly the same, 1 means that one is a part of the other, and 0 is
    different.
    """
    full, full_other = in_one_word(name), in_one_word(other)
    words, words_other = core(name, city), core(other, city)
    same_name = bool(full) and full == full_other
    same_words = bool(words) and words == words_other
    if same_name or same_words:
        return 3
    # Lokal Mueller and Lokal Müller, Cafe Fontana and Caffe Fontana. Short names are too easy to
    # mix up
    for one, two, least in (
        (full, full_other, 6),
        ("".join(sorted(words)), "".join(sorted(words_other)), 5),
    ):
        if min(len(one), len(two)) >= least and is_nearly_same(one, two):
            return 2
    shared = words & words_other
    if not shared:
        return 0
    one_is_a_part = shared in (words, words_other)
    return int(one_is_a_part and max(map(len, shared)) >= 4)


def match(place: Place, other: Place, city: str) -> int:
    """Say how sure it is that two rows are the same business.

    From 6, the best, to 0, which means no.
    """
    away, close = meters(place, other), same_address(place, other)
    if away > 300 and not close:
        return 0
    like = likeness(place["name"], other["name"], city)
    if set(keys(place)) & set(keys(other)):  # the bar in a hotel can have the phone of the hotel
        return 3 + like if like or other.get("sure", True) else 0
    if not like or away > 300 or is_hotel_and_restaurant(place["name"], other["name"]):
        return 0
    conflict = has_other_contacts(place, other)
    both_have_address = bool(place["address"] and other["address"])
    very_close = close or away < 60
    if like == 3:
        # One business can have an old and a new phone number, but then the full name is the same
        if conflict and simplify(place["name"]) != simplify(other["name"]):
            return 0
        nothing_against_it = not conflict and not both_have_address
        return 3 if very_close or (away < 150 and nothing_against_it) else 0
    if conflict:
        return 0
    if like == 2:
        return 2 if very_close else 0
    next_door = away < 25 and not both_have_address
    return 1 if close or next_door else 0  # Stein Lounge is not always Stein


def finder_for(places: Iterable[Place]) -> Callable[[Place], Iterable[Place]]:
    """Return a function that lists the places near a row, or with the same phone or website.

    So not every row is compared with every place. A point on the map can also be wrong.
    """
    squares: dict[object, list[Place]] = {}
    for place in places:
        for square in (round(place["latitude"], 2), round(place["longitude"], 2)), *keys(place):
            squares.setdefault(square, []).append(place)

    def candidates(row):
        north, east = round(row["latitude"], 2), round(row["longitude"], 2)
        steps = itertools.product((-0.01, 0, 0.01), repeat=2)
        around = [(round(north + up, 2), round(east + right, 2)) for up, right in steps]
        return {
            place["id"]: place
            for square in (*around, *keys(row))
            for place in squares.get(square, ())
        }.values()

    return candidates


def has_link_only(place: Place) -> bool:
    host = urlsplit(place["website"]).hostname
    return bool(host and is_directory(host))


def merge(places: list[Place], more: list[Place], city: str = "") -> list[Place]:
    """Fill the gaps of the places from the other source, and add its other sure businesses."""
    result: list[Place] = [{**place, "on_both_maps": False} for place in places]
    candidates = finder_for(result)
    partners: dict[int, list[tuple]] = {}
    new = []
    for row in more:
        found = sorted(
            (
                (points, -meters(place, row), index, place)
                for index, place in enumerate(candidates(row))
                if (points := match(place, row, city))
            ),
            key=lambda one: one[:3],
            reverse=True,
        )
        if not found:
            new.append(row)
            continue
        for points, _, _, place in found:
            place["on_both_maps"] = place["on_both_maps"] or points >= 2
        points, distance, _, place = found[0]
        # With two that fit equally well, nobody can say which one it is, if not one is much closer
        if len(found) == 1 or found[1][0] < points or -found[1][1] > 3 * max(5, -distance):
            partners.setdefault(id(place), []).append((points, row))
        else:
            new.append(row)
    for place in result:
        # The best match first. A link to Facebook or Booking only counts if no other row has a real
        # website
        for _, row in sorted(
            partners.get(id(place), []),
            reverse=True,
            key=lambda one: (one[0], not has_link_only(one[1]), one[1].get("confidence", 1)),
        ):
            if row["website"] and has_link_only(place) and not has_link_only(row):
                place["website"] = ""
            fill_empty_cells(place, row)
    return result + without_repeats([row for row in new if row.get("sure", True)])


def without_repeats(rows: list[Place]) -> list[Place]:
    """The same phone or website, and the same address or less than 300 meters apart: one business."""
    kept: list[Place] = []
    known: dict[str, list[Place]] = {}
    for row in rows:
        same = next(
            (
                other
                for key in keys(row)
                for other in known.get(key, [])
                if meters(row, other) < 300
                or row["address"].casefold() == other["address"].casefold() != ""
            ),
            None,
        )
        if same:
            fill_empty_cells(same, row)
        else:
            same = row.copy()
            kept.append(same)
        for key in keys(row):
            known.setdefault(key, []).append(same)
    return kept
