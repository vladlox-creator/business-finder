"""Find businesses in OpenStreetMap, the free map that anyone can edit.

Two public services answer: Nominatim finds the city, Overpass lists the businesses inside it.
"""
import re
import time
from urllib.parse import urlsplit

from web import api

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = "https://overpass-api.de/api/interpreter"

# What you type -> how the map calls it. Add a line to support one more kind of business.
KINDS = {
    "bakery": ["shop=bakery"],
    "bar": ["amenity=bar", "amenity=pub"],
    "beauty salon": ["shop=beauty"],
    "bicycle shop": ["shop=bicycle"],
    "bookshop": ["shop=books"],
    "cafe": ["amenity=cafe"],
    "car dealer": ["shop=car"],
    "car repair": ["shop=car_repair"],
    "clothes shop": ["shop=clothes"],
    "dentist": ["amenity=dentist", "healthcare=dentist"],
    "doctor": ["amenity=doctors", "healthcare=doctor"],
    "driving school": ["amenity=driving_school"],
    "electrician": ["craft=electrician"],
    "estate agent": ["office=estate_agent"],
    "florist": ["shop=florist"],
    "gym": ["leisure=fitness_centre"],
    "hairdresser": ["shop=hairdresser"],
    "hotel": ["tourism=hotel"],
    "language school": ["amenity=language_school"],
    "lawyer": ["office=lawyer"],
    "optician": ["shop=optician"],
    "pharmacy": ["amenity=pharmacy"],
    "photographer": ["craft=photographer", "shop=photo"],
    "physiotherapist": ["healthcare=physiotherapist"],
    "plumber": ["craft=plumber"],
    "restaurant": ["amenity=restaurant"],
    "tattoo studio": ["shop=tattoo"],
    "vet": ["amenity=veterinary"],
}
NUMBER_FIRST = {"au", "ca", "fr", "gb", "ie", "nz", "us"}  # "12 High Street", not "High Street 12"


def find_city(name):
    """Return the best match for a city name, or None."""
    time.sleep(1)  # the rules of the service: at most one question a second
    response = api.get(NOMINATIM, timeout=60, params={
        "q": name, "format": "jsonv2", "featureType": "settlement", "addressdetails": 1, "limit": 10,
        "accept-language": "en"})
    response.raise_for_status()
    for place in response.json():
        # Only something with a border can be searched inside. A single point cannot.
        if place["osm_type"] in ("relation", "way"):
            start = 3_600_000_000 if place["osm_type"] == "relation" else 2_400_000_000
            return {"name": place["name"], "full_name": place["display_name"], "area": start + place["osm_id"],
                    "country": place.get("address", {}).get("country_code", "")}
    return None


def find_places(area, tags):
    """Ask for everything in the area that has one of the tags, for example shop=bakery."""
    wanted = ""
    for tag in tags:
        if not re.fullmatch(r"[\w:]+=[\w:;-]+", tag):
            raise ValueError(f"a tag looks like shop=bakery, not {tag!r}")
        key, value = tag.split("=")
        wanted += f'nwr["{key}"="{value}"](area.city);'
    response = api.post(OVERPASS, timeout=200, data={
        "data": f"[out:json][timeout:180];area({area})->.city;({wanted});out center tags;"})
    response.raise_for_status()
    answer = response.json()
    if "error" in answer.get("remark", ""):  # the service says 200 even when it gave up halfway
        raise ValueError(f"the map service could not finish: {answer['remark']}")
    return answer["elements"]


def first(tags, *names):
    """Return the first tag that has a value."""
    return next((" ".join(tags[name].split()) for name in names if tags.get(name, "").strip()), "")


def clean_phone(text):
    """Return all numbers once, without texts that are not a phone number."""
    numbers = [part.strip() for part in text.split(";") if len(re.sub(r"\D", "", part)) >= 3]
    return ", ".join(dict.fromkeys(numbers))


def clean_website(text):
    """Return one full address. People often write www.example.com without https://."""
    url = text.split(";")[0].strip()
    if url and not re.match(r"https?://", url, re.I):
        url = "https://" + url.lstrip("/")
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return url if "." in host and " " not in url else ""


def parse_place(element, city, country):
    """Turn one thing on the map into a row. Raise ValueError if it has no name."""
    tags = element["tags"]
    name = first(tags, "name", "brand", "operator")
    if not name:
        raise ValueError("a place without a name")
    where = element.get("center", element)
    street, number = first(tags, "addr:street", "addr:place"), first(tags, "addr:housenumber")
    address = f"{number} {street}" if country in NUMBER_FIRST else f"{street} {number}"
    return {
        "id": f"{element['type']}/{element['id']}",
        "name": name,
        "address": address.strip() if street else "",
        "postcode": first(tags, "addr:postcode"),
        "city": first(tags, "addr:city") or city,
        "phone": clean_phone(first(tags, "phone", "contact:phone", "contact:mobile", "mobile")),
        "website": clean_website(first(tags, "website", "contact:website", "url")),
        "map_email": first(tags, "email", "contact:email"),
        "opening_hours": first(tags, "opening_hours"),
        "latitude": where["lat"],
        "longitude": where["lon"],
        "map_link": f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
    }
