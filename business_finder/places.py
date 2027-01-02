"""Find businesses in OpenStreetMap, the free map that anyone can edit.

Two public services answer: Nominatim finds the city, Overpass lists the businesses inside it.
"""

import itertools
import math
import os
import re
import time
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qs, urlsplit

from business_finder.rows import City, Element, Place
from business_finder.social import social_page
from business_finder.web import Question, api

BORDERS = {
    "relation": 3_600_000_000,
    "way": 2_400_000_000,
}  # how Overpass numbers the areas inside them
CITIES = {"city", "town", "village", "municipality", "hamlet"}
SAME_CITY = 40_000  # meters
NEAR = 25  # meters to the nearest address
CIRCLE = 10_000  # meters around a city that has no border on the map
# The rules of Nominatim: people must be able to switch to another server without changing the
# program
NOMINATIM = (os.environ.get("NOMINATIM_URL") or "https://nominatim.openstreetmap.org").rstrip("/")
OVERPASS = os.environ.get("OVERPASS_URL") or "https://overpass-api.de/api/interpreter"

# What you type -> how the map calls it. Add a line to support one more kind of business.
KINDS = {
    "bakery": ["shop=bakery", "shop=pastry", "craft=bakery"],
    "bar": ["amenity=bar", "amenity=pub"],
    "beauty salon": ["shop=beauty"],
    "bicycle shop": ["shop=bicycle"],
    "bookshop": ["shop=books"],
    "cafe": ["amenity=cafe", "shop=coffee"],
    "car dealer": ["shop=car"],
    "car repair": ["shop=car_repair", "shop=tyres"],
    "clothes shop": ["shop=clothes", "shop=boutique"],
    "dentist": ["amenity=dentist", "healthcare=dentist"],
    "doctor": ["amenity=doctors", "healthcare=doctor"],
    "driving school": ["amenity=driving_school"],
    "electrician": ["craft=electrician"],
    "estate agent": ["office=estate_agent", "shop=estate_agent"],
    "florist": ["shop=florist"],
    "gym": ["leisure=fitness_centre"],
    "hairdresser": ["shop=hairdresser"],
    "hotel": ["tourism=hotel", "tourism=motel", "tourism=guest_house"],
    "language school": ["amenity=language_school"],
    "lawyer": ["office=lawyer"],
    "optician": ["shop=optician", "healthcare=optometrist"],
    "pharmacy": ["amenity=pharmacy", "healthcare=pharmacy"],
    "photographer": ["craft=photographer", "shop=photo"],
    "physiotherapist": ["healthcare=physiotherapist"],
    "plumber": ["craft=plumber"],
    "restaurant": ["amenity=restaurant"],
    "tattoo studio": ["shop=tattoo"],
    "toy shop": ["shop=toys"],
    "vet": ["amenity=veterinary"],
}
# "12 High Street", not "High Street 12"
NUMBER_FIRST = {
    "au",
    "ca",
    "fr",
    "gb",
    "gh",
    "ie",
    "in",
    "ke",
    "lk",
    "ng",
    "nz",
    "ph",
    "sg",
    "ug",
    "us",
    "za",
}


def split_cities(text: str) -> list[str]:
    """Return the cities in "Leeds, UK; York, UK", every one once."""
    return list(dict.fromkeys(" ".join(city.split()) for city in text.split(";") if city.strip()))


def title_of(kind: str, city: Mapping[str, Any]) -> str:
    """Cafes in Bristol, United Kingdom"""
    if kind == "car repair":
        kind = "car repair shop"
    many = f"{kind[:-1]}ies" if re.search(r"[^aeiou]y$", kind) else f"{kind}s"
    return f"{many.capitalize()} in {city['name']}, {city['country_name']}"


def search(name: str) -> list[Element]:
    """Ask Nominatim for every place with this name, the best known first."""
    time.sleep(1)  # the rules of the service: at most one question a second
    question: Question = {
        "q": name,
        "format": "jsonv2",
        "featureType": "settlement",
        "addressdetails": 1,
        "limit": 20,
        "accept-language": "en",
    }
    response = api.get(f"{NOMINATIM}/search", timeout=60, params=question)
    response.raise_for_status()
    return response.json()


def meters(a: Mapping[str, Any], b: Mapping[str, Any]) -> float:
    """Distance between two places. Good enough inside one city."""
    north = (a["latitude"] - b["latitude"]) * 111_000
    east = (a["longitude"] - b["longitude"]) * 111_000 * math.cos(math.radians(a["latitude"]))
    return math.hypot(north, east)


def size(place: Element) -> float:
    south, north, west, east = map(float, place["boundingbox"])
    return (north - south) * (east - west)


def inside(place: Mapping[str, Any], results: list[Element]) -> str:
    """Return how Overpass should search inside a city: in its border, or in a circle.

    Porto is a city and also a region with 18 towns, so the border of the city itself comes first.
    Some cities have only a bigger one: for Belgrade, it is the county "City of Belgrade". If the
    map has only a point, it is a circle.
    """

    def how_good(other):
        kind = other["addresstype"]
        return (
            kind in CITIES,
            kind != "municipality",
            size(other),
        )  # a municipality can have many towns

    near = [
        other
        for other in results
        if other["osm_type"] in BORDERS and meters(place, other) < SAME_CITY
    ]
    same = [other for other in near if other["name"] == place["name"]]
    longer = [other for other in near if place["name"] in other["name"]]
    if same or longer:
        border = max(same or longer, key=how_good)
        return f"area:{BORDERS[border['osm_type']] + border['osm_id']}"
    return f"around:{CIRCLE},{place['latitude']},{place['longitude']}"


def find_cities(name: str) -> list[City]:
    """Return the different cities with this name, the best known first."""

    def positions(results):
        return [
            {**place, "latitude": float(place["lat"]), "longitude": float(place["lon"])}
            for place in results
        ]

    results = positions(search(name))
    cities: list[City] = []
    for place in results:
        # The first result can be anything, but a state far away with the same name is not another
        # city
        if cities and (
            place["addresstype"] not in CITIES
            or any(meters(place, city) < SAME_CITY for city in cities)
        ):
            continue
        country = place.get("address", {})
        cities.append(
            {
                "name": place["name"],
                "full_name": place["display_name"],
                "known": place["importance"],
                "country": country.get("country_code", ""),
                "country_name": country.get("country", ""),
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "inside": inside(place, results),
            }
        )
    if cities and cities[0]["inside"].startswith("around"):
        # A name in another alphabet finds the point, and the English name often finds the border
        # too
        best = cities[0]
        best["inside"] = inside(best, positions(search(f"{best['name']}, {best['country_name']}")))
    return cities


def border(where: str) -> list[list[Any]]:
    """Return the border of a city as rings of points (longitude, latitude).

    A city can have islands and holes.
    """
    kind, _, rest = where.partition(":")
    if kind == "around":
        meters_around, latitude, longitude = map(float, rest.split(","))
        north = meters_around / 111_000
        east = north / math.cos(math.radians(latitude))
        steps = [math.radians(degrees) for degrees in range(0, 361, 10)]
        return [
            [
                (longitude + east * math.cos(step), latitude + north * math.sin(step))
                for step in steps
            ]
        ]
    number = int(rest)
    letter, start = (
        ("R", BORDERS["relation"]) if number >= BORDERS["relation"] else ("W", BORDERS["way"])
    )
    time.sleep(1)
    question: Question = {
        "osm_ids": f"{letter}{number - start}",
        "format": "jsonv2",
        "polygon_geojson": 1,
        "polygon_threshold": 0.001,
    }
    response = api.get(f"{NOMINATIM}/lookup", timeout=60, params=question)
    response.raise_for_status()
    found = response.json()
    shape: dict[str, Any] = found[0]["geojson"] if found else {"type": ""}
    if shape["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError("the map has no border for this city now")
    if shape["type"] == "Polygon":
        return shape["coordinates"]
    return [ring for part in shape["coordinates"] for ring in part]


def is_clear(cities: list[City], name: str) -> bool:
    """Paris is clear, because the one in France is much better known. Springfield is not."""
    return (
        len(cities) == 1
        or cities[0]["full_name"] == name
        or cities[0]["known"] - cities[1]["known"] > 0.1
    )


def find_places(where: str, tags: list[str]) -> list[Element]:
    """Ask for everything in the city that has one of the tags, for example shop=bakery."""
    wanted = ""
    for tag in tags:
        if not re.fullmatch(r"[\w:]+=[\w:;-]+", tag):
            raise ValueError(f"a tag looks like shop=bakery, not {tag!r}")
        key, value = tag.split("=")
        wanted += f'nwr["{key}"="{value}"]({where});nwr["disused:{key}"="{value}"]({where});'
    response = api.post(
        OVERPASS, timeout=200, data={"data": f"[out:json][timeout:180];({wanted});out center meta;"}
    )
    response.raise_for_status()
    answer = response.json()
    if "error" in answer.get("remark", ""):  # the service says 200 even when it gave up halfway
        raise ValueError(
            "this search is too big for the free map service. Try one district, for example "
            '"Brooklyn, New York"'
        )
    # The answer also has the names of the mappers. Nobody needs them here
    return [
        {
            name: element[name]
            for name in ("type", "id", "lat", "lon", "center", "tags", "timestamp")
            if name in element
        }
        for element in answer["elements"]
    ]


def is_former(element: Element, tags: list[str]) -> bool:
    """disused:tourism=hotel was a hotel, and is none anymore."""

    def has(start):
        return any(
            element["tags"].get(start + key) == value
            for key, value in (tag.split("=") for tag in tags)
        )

    return has("disused:") and not has("")


def last_edit(element: Element) -> str:
    """Return the day when somebody last changed the place on the map, or looked at it there."""
    days = [
        element.get("timestamp", ""),
        *(
            element["tags"].get(tag, "")
            for tag in ("check_date", "check_date:opening_hours", "survey:date")
        ),
    ]
    return max((day[:10] for day in days if re.match(r"20\d\d-\d\d-\d\d", day)), default="")


def first_value(tags: dict[str, str], *names: str) -> str:
    """Return the first tag that has a value."""
    return next((" ".join(tags[name].split()) for name in names if tags.get(name, "").strip()), "")


def clean_phone(text: str) -> str:
    """Return all numbers once, without texts that are not a phone number."""
    numbers = [part.strip() for part in text.split(";") if len(re.sub(r"\D", "", part)) >= 3]
    return ", ".join(dict.fromkeys(numbers))


def clean_website(text: str) -> str:
    """Return one full address. People often write www.example.com without https://."""
    url = text.split(";")[0].strip()
    if re.match(r"(https?://)?(www\.)?google\.[a-z.]+/url\?", url, re.I):  # the real link is inside
        links = parse_qs(urlsplit(url).query)
        url = next((link for name in ("url", "q") for link in links.get(name, [])), "")
    if url and not re.match(r"https?://", url, re.I):
        url = "https://" + url.lstrip("/")
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return url if "." in host and " " not in url else ""


def fill_empty_cells(place: Place, other: Place) -> None:
    """Copy the details that the first row does not have, and name the source."""
    copied = False
    if other["website"] and (not place["website"] or place["website"] == other["website"]):
        place["unsure_website"] = other.get("unsure_website", False) and (
            not place["website"] or place.get("unsure_website", False)
        )
    for field, value in other.items():
        if (
            value
            and field in place
            and field not in ("closed", "unsure_website")
            and not place[field]  # type: ignore[literal-required]
        ):
            place[field] = value  # type: ignore[literal-required]
            copied = True
    if copied and other["source"] not in place["source"]:
        place["source"] += " + " + other["source"]
    if place.get("closed"):  # another row on the map can say that the business is open
        place["closed"] = other.get("closed", True)


def is_inside(east: float, north: float, rings: list[list[Any]]) -> bool:
    """Draw a line from the point to the east.

    If it crosses the border an odd number of times, we are inside.
    """
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in itertools.pairwise(ring):
            if (y1 > north) != (y2 > north) and east < (x2 - x1) * (north - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def how_far(place: Place, element: Element) -> float:
    """Return the meters from a business to something on the map.

    0 inside a building, or else to its nearest wall.
    """
    points = [(point["lon"], point["lat"]) for point in element.get("geometry", [element]) if point]
    if (
        not points or abs(points[0][1] - place["latitude"]) > 0.01
    ):  # a kilometer, and no house is so big
        return math.inf
    if is_inside(place["longitude"], place["latitude"], [points]):
        return 0.0
    east = 111_000 * math.cos(math.radians(place["latitude"]))
    flat = [((x - place["longitude"]) * east, (y - place["latitude"]) * 111_000) for x, y in points]
    best = min(math.hypot(x, y) for x, y in flat)
    for (x1, y1), (x2, y2) in itertools.pairwise(flat):
        if length := (x2 - x1) ** 2 + (y2 - y1) ** 2:
            along = min(1, max(0, -(x1 * (x2 - x1) + y1 * (y2 - y1)) / length))
            best = min(best, math.hypot(x1 + along * (x2 - x1), y1 + along * (y2 - y1)))
    return best


def nearest_addresses(places: list[Place], country: str) -> list[str]:
    """Return the nearest address on the map for each place, or "" if there is none close by.

    It is often the house next door, so never use it as the address of the business.
    """
    wanted = "".join(
        f'nwr["addr:housenumber"](around:{NEAR},{place["latitude"]:.6f},{place["longitude"]:.6f});'
        for place in places
    )
    response = api.post(
        OVERPASS, timeout=200, data={"data": f"[out:json][timeout:180];({wanted});out tags geom;"}
    )
    response.raise_for_status()
    answer = response.json()
    if "error" in answer.get("remark", ""):
        raise ValueError("the map service gave up")
    known = [
        (element, address)
        for element in answer["elements"]
        if element["type"] != "relation" and (address := street_address(element["tags"], country))
    ]
    result = []
    for place in places:
        found = [(how_far(place, element), address) for element, address in known]
        result.append(min((one for one in found if one[0] <= NEAR), default=(0, ""))[1])
    return result


def is_branded(name: str, tags: dict[str, str]) -> bool:
    """Say if the map knows the brand, and the name has it.

    A pub can also show the brand of its beer. A hotel has no such brands: with a brand that is not
    its own name, it belongs to a group.
    """
    brand, name = tags.get("brand", "").casefold(), name.casefold()
    if tags.get("tourism") == "hotel" and brand and brand != name:
        return True
    return "brand:wikidata" in tags and (not brand or brand in name or name in brand)


def is_closed(tags: dict[str, str]) -> bool:
    """The place is still on the map, but not open now: a hotel that is rebuilt, for example."""
    hours = tags.get("opening_hours", "").strip().casefold()
    return "yes" in (tags.get("disused"), tags.get("abandoned")) or bool(
        re.fullmatch(r'(closed|off)( *".*")?', hours)
    )


def street_address(tags: dict[str, str], country: str) -> str:
    """Return the street and the number in the order of the country, or "" without a street."""
    street, number = (
        first_value(tags, "addr:street", "addr:place"),
        first_value(tags, "addr:housenumber"),
    )
    return (
        (f"{number} {street}" if country in NUMBER_FIRST else f"{street} {number}").strip()
        if street
        else ""
    )


def map_page(network: str, tags: dict[str, str]) -> str:
    """Return the page on Facebook or Instagram. Many write it into the field for the website."""
    own = first_value(tags, f"contact:{network}", network)
    website = clean_website(first_value(tags, "website", "contact:website", "url"))
    return social_page(network, own, name_is_enough=True) or social_page(network, website)


def parse_place(element: Element, city: str, country: str) -> Place:
    """Turn one thing on the map into a row. Raise ValueError if it has no name."""
    tags = element["tags"]
    name = first_value(tags, "name", "brand", "operator")
    if not name:
        raise ValueError("a place without a name")
    where = element.get("center", element)
    # Japan has no street names: the address is a quarter, a block and a house number
    block = "-".join(
        filter(
            None, (first_value(tags, "addr:block_number"), first_value(tags, "addr:housenumber"))
        )
    )
    area = " ".join(
        filter(
            None,
            (first_value(tags, "addr:quarter"), first_value(tags, "addr:neighbourhood"), block),
        )
    )
    address = (
        street_address(tags, country)
        or first_value(tags, "addr:full")
        or (area if block and area != block else "")
    )
    return {
        "id": f"{element['type']}/{element['id']}",
        "name": name,
        "address": address,
        "postcode": first_value(tags, "addr:postcode"),
        "city": first_value(tags, "addr:city") or city,
        "phone": clean_phone(
            first_value(tags, "phone", "contact:phone", "contact:mobile", "mobile")
        ),
        "website": clean_website(first_value(tags, "website", "contact:website", "url")),
        "map_email": first_value(tags, "email", "contact:email"),
        "map_facebook": map_page("facebook", tags),
        "map_instagram": map_page("instagram", tags),
        "opening_hours": first_value(tags, "opening_hours"),
        "latitude": where["lat"],
        "longitude": where["lon"],
        "map_link": f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
        "chain": is_branded(name, tags),
        "closed": is_closed(tags),
        "edited": last_edit(element),
        "source": "OpenStreetMap contributors, ODbL",
    }
