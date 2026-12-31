"""A second source: Overture Maps, open data about places from Meta, Microsoft, Foursquare and others.

It fills empty cells of the businesses on the map. Its other businesses are added only if you want them: it knows far
more than OpenStreetMap in many cities, but also has more old and doubtful ones.
The data is one very big table in the cloud. DuckDB reads only the rows of one city from it.
"""
import itertools
import re
from urllib.parse import urlsplit

import duckdb

from business_finder.check import simple_street, simplify
from business_finder.emails import main_domain
from business_finder.places import clean_website, fill_empty_cells, meters
from business_finder.web import api
from business_finder.words import GENERAL_WORDS, NOT_A_NAME, is_directory

BUCKET = "https://overturemaps-us-west-2.s3.amazonaws.com/"
FOOD = {"bar", "bistro", "cafe", "restaurant", "restaurante", "ristorante"}
SURE = 0.7  # Overture says from 0 to 1 how sure it is that a place exists

# What you type -> how Overture calls it
CATEGORIES = {
    "bakery": ["bakery"], "bar": ["bar"], "beauty salon": ["beauty_salon"], "bicycle shop": ["bike_store"],
    "bookshop": ["bookstore"], "cafe": ["cafe", "coffee_shop"], "car dealer": ["auto_dealer", "used_auto_dealer"],
    "car repair": ["automotive_repair"], "clothes shop": ["clothing_store", "fashion_boutique"],
    "dentist": ["dental_clinic"], "doctor": ["doctors_office"], "driving school": ["driving_school"],
    "electrician": ["electrician"], "estate agent": ["real_estate_agent"], "florist": ["florist"], "gym": ["gym"],
    "hairdresser": ["hair_salon", "barber"], "hotel": ["hotel", "guest_house"],
    "language school": ["language_school"], "lawyer": ["attorney_or_law_firm"],
    "optician": ["eyewear_store", "optometry"],
    "pharmacy": ["pharmacy"], "photographer": ["photography_service"], "physiotherapist": ["physical_therapy"],
    "plumber": ["plumbing"], "restaurant": ["restaurant"], "tattoo studio": ["tattoo_and_piercing"],
    "vet": ["veterinary_care"],
    "toy shop": ["toy_store"],
}


def newest_release():
    """Return the name of the newest release, for example 2026-12-16.0. Old ones are deleted after some weeks."""
    response = api.get(BUCKET, params={"list-type": "2", "prefix": "release/", "delimiter": "/"}, timeout=60)
    response.raise_for_status()
    releases = re.findall(r"<Prefix>release/(\d{4}-\d\d-\d\d\.\d+)/</Prefix>", response.text)
    if not releases:
        raise ValueError("cannot find the Overture data")
    return max(releases)


def is_inside(east, north, rings):
    """Draw a line from the point to the east. If it crosses the border an odd number of times, we are inside."""
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in itertools.pairwise(ring):
            if (y1 > north) != (y2 > north) and east < (x2 - x1) * (north - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def find_more(kind, rings, city):
    """Return the businesses inside the border as rows, like parse_place() does for OpenStreetMap."""
    points = [point for ring in rings for point in ring]
    west, east = min(x for x, _ in points), max(x for x, _ in points)
    south, north = min(y for _, y in points), max(y for _, y in points)
    files = f"s3://overturemaps-us-west-2/release/{newest_release()}/theme=places/type=place/*.parquet"
    try:
        with duckdb.connect() as cloud:
            cloud.execute("INSTALL httpfs; LOAD httpfs; SET s3_region = 'us-west-2'")
            found = cloud.execute("""
                SELECT id, names."primary", addresses[1].freeform, addresses[1].postcode, addresses[1].locality,
                       phones, websites, emails, bbox.xmin, bbox.ymin, sources[1].dataset, sources[1].license
                FROM read_parquet(?)
                WHERE bbox.xmin BETWEEN ? AND ? AND bbox.ymin BETWEEN ? AND ?
                  AND confidence >= ? AND operating_status IS DISTINCT FROM 'permanently_closed'
                  AND list_has_any(taxonomy.hierarchy, ?)""",
                [files, west, east, south, north, SURE, CATEGORIES[kind]]).fetchall()
    except duckdb.Error as problem:
        raise ValueError(f"Overture did not answer: {str(problem)[:200]}") from problem
    return [make_row(place, city) for place in found if place[1] and is_inside(place[8], place[9], rings)]


def make_row(place, city):
    number, name, address, postcode, town, phones, websites, emails, longitude, latitude, company, license_name = place
    return {
        "id": f"overture/{number}",
        "name": " ".join(name.split()),
        "address": " ".join((address or "").split()),
        "postcode": postcode or "",
        "city": town or city,
        "phone": ", ".join(phones or []),
        "website": clean_website((websites or [""])[0]),
        "map_email": " ".join(emails or []),
        "opening_hours": "",
        "latitude": latitude,
        "longitude": longitude,
        "map_link": f"https://www.openstreetmap.org/?mlat={latitude:.6f}&mlon={longitude:.6f}#map=18/{latitude:.6f}/"
                    f"{longitude:.6f}",
        "chain": False,
        "unsure_website": True,
        "source": f"Overture Maps ({company}), {license_name}",
    }


def keys(place):
    """What two rows of one business have in common: a phone number or their own website."""
    for phone in place["phone"].split(","):
        digits = re.sub(r"\D", "", phone)
        if len(digits) >= 7:
            yield digits[-8:]  # without the country code, because people write it in different ways
    host = urlsplit(place["website"]).hostname or ""
    if host and not is_directory(host):
        yield main_domain(host)


def core(name, city):
    """The words that make a name special: Hotel Stein, Stein and Stein Hotel Salzburg are all {stein}."""
    return frozenset(simplify(name).split()) - GENERAL_WORDS - set(simplify(city).split())


def is_own_name(website, place):
    """hotel-stein-graz.at and stein.wixsite.com belong to Hotel Stein in Graz. stein-band.at may not."""
    host = (urlsplit(website).hostname or "").removeprefix("www.")
    ending = main_domain(host).partition(".")[2]
    own = {word for word in simplify(f"{place['name']} {place['city']} {place['address']}").split() if len(word) > 1}
    general = {word for word in NOT_A_NAME | GENERAL_WORDS if len(word) > 3}  # a short one is in many others
    words = sorted(own | general, key=len, reverse=True)

    def rest(part):  # what is left without the words that we know
        part = re.sub(r"[\W\d_]", "", part)
        for word in words:
            part = part.replace(word, " ")
        return part.replace(" ", "")
    return any(len(rest(part)) <= 3 for part in host.removesuffix(f".{ending}").split("."))


def has_other_contacts(place, other):
    """Both have a phone or both have a website, but not the same one: a hotel and the restaurant next door."""
    ours, theirs = set(keys(place)), set(keys(other))
    return any(mine and yours and not mine & yours for mine, yours in (
        ({key for key in ours if key.isdigit()}, {key for key in theirs if key.isdigit()}),
        ({key for key in ours if not key.isdigit()}, {key for key in theirs if not key.isdigit()})))


def is_hotel_and_restaurant(name, other):
    """Restaurant Stein in the house of Hotel Stein often has its own website."""
    one, two = simplify(name), simplify(other)
    return ("hotel" in one) != ("hotel" in two) and bool(FOOD & set((two if "hotel" in one else one).split()))


def is_next_to(place, other):
    away = meters(place, other)
    street = simple_street(place["address"])
    return away < 60 or (away < 300 and any(map(str.isdigit, street)) and street == simple_street(other["address"]))


def merge(places, more, city=""):
    """Add the new businesses. If one is already there, only fill its empty cells and name both sources.

    The same business means the same phone or website, and the same address or less than 300 meters apart.
    Or nearly the same name in the same place, if nothing speaks against it.
    (The same name is checked for all sources later.)
    """
    names: dict[frozenset[str], list[dict]] = {}
    known: dict[str, list[dict]] = {}
    result = [dict(place) for place in places]
    for place in result:
        names.setdefault(core(place["name"], city), []).append(place)
        for key in keys(place):
            known.setdefault(key, []).append(place)
    names.pop(frozenset(), None)  # only general words: Hotel Restaurant
    for place in more:
        same = next((other for key in keys(place) for other in known.get(key, []) if meters(place, other) < 300
                     or place["address"].casefold() == other["address"].casefold() != ""), None)
        near = [other for other in names.get(core(place["name"], city), []) if is_next_to(place, other)]
        if not same and len(near) == 1:  # with two, nobody can say which one it is
            [other] = near
            if not has_other_contacts(place, other) and not is_hotel_and_restaurant(place["name"], other["name"]):
                same = other
        if same:
            fill_empty_cells(same, place)
        else:
            same = dict(place)
            result.append(same)
        for key in keys(place):
            known.setdefault(key, []).append(same)
    return result
