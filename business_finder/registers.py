"""Read the official lists of businesses in some countries. What is in such a list is really there.

Every reader returns entries: dicts with an id, the names, the address and, if the list has them,
the position, the day of the last inspection, and the day when it closed.
"""

import csv
import io
import itertools
import math
import re
import time
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import Any
from xml.etree import ElementTree

from business_finder.check import simplify
from business_finder.places import meters
from business_finder.rows import Entry, Place
from business_finder.web import Question, api

FOOD = {"bakery", "bar", "cafe", "restaurant"}
# What France calls each kind. Without the kinds that share a number with many others
FRENCH = {
    "bakery": ["10.71C", "10.71D", "47.24Z"],
    "bar": ["56.30Z"],
    "beauty salon": ["96.02B"],
    "bicycle shop": ["47.64Z", "95.29Z"],
    "bookshop": ["47.61Z"],
    "cafe": ["56.30Z", "56.10A", "56.10C"],
    "car dealer": ["45.11Z"],
    "car repair": ["45.20A"],
    "clothes shop": ["47.71Z"],
    "dentist": ["86.23Z"],
    "doctor": ["86.21Z", "86.22C"],
    "driving school": ["85.53Z"],
    "electrician": ["43.21A"],
    "estate agent": ["68.31Z"],
    "florist": ["47.76Z"],
    "gym": ["93.13Z"],
    "hairdresser": ["96.02A"],
    "hotel": ["55.10Z"],
    "lawyer": ["69.10Z"],
    "optician": ["47.78A"],
    "pharmacy": ["47.73Z"],
    "photographer": ["74.20Z"],
    "physiotherapist": ["86.90E"],
    "plumber": ["43.22A"],
    "restaurant": ["56.10A", "56.10C"],
    "toy shop": ["47.65Z"],
    "vet": ["75.00Z"],
}
FRENCH_LIST = "https://recherche-entreprises.api.gouv.fr/near_point"
FRENCH_LIMIT = 10_000  # it shows no more businesses for one question
FRENCH_WORKERS, FRENCH_PAUSE = 4, 0.65  # together 6 questions a second, and it allows 7

BRITISH_LIST = "https://api.ratings.food.gov.uk/Establishments"
# Restaurants, shops, takeaways, bars, hotels, other caterers, vans and producers. Without schools
# and hospitals
BRITISH_TYPES = (1, 4613, 7839, 7841, 7842, 7843, 7844, 7846)
PAGE = 5000
MILE = 1609

DANISH_LIST = "https://pub.fvst.dk/publikationer/Smileydata.xml"
NEW_YORK_LIST = "https://data.cityofnewyork.us/resource/43nn-pn8j.json"
# The city and its five parts. Jersey City is as close, but it is another state
NEW_YORK = {
    "new york",
    "city of new york",
    "manhattan",
    "brooklyn",
    "queens",
    "bronx",
    "the bronx",
    "staten island",
}
NORWEGIAN_LIST = "https://smilefjes.mattilsynet.no/api/tilsyn.csv"


def real_day(text: str) -> str:
    """Return a day like 2026-05-03, or "" if there is no such day."""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return ""


def entry(
    number: int | str,
    names: Iterable[str | None],
    address: str | None,
    latitude: Any = None,
    longitude: Any = None,
    **more: Any,
) -> Entry:
    """One line of a register. Some lists hide the position of a business, or have none at all."""
    try:
        latitude, longitude = float(latitude), float(longitude)
    except (TypeError, ValueError):
        latitude = longitude = None
    names = [name for name in dict.fromkeys(names) if name and simplify(name)]
    return {
        "id": str(number),
        "names": names,
        "address": address or "",
        "latitude": latitude,
        "longitude": longitude,
        "postcode": "",
        "town": "",
        "checked": "",
        "closed": "",
        "no_ads": False,
        **more,  # type: ignore[typeddict-item]
    }


def circle(places: list[Place]) -> tuple[dict[str, float], float]:
    """Return the middle of the places, and the meters to the one that is farthest away."""
    middle = {
        name: (min(place[name] for place in places) + max(place[name] for place in places)) / 2
        for name in ("latitude", "longitude")
    }
    return middle, max(meters(middle, place) for place in places) + 300


def read_british(places: list[Place], kind: str, say: Callable[[str], object]) -> list[Entry]:
    middle, size = circle(places)
    found = []
    for number in BRITISH_TYPES:
        page = 1
        while True:
            response = api.get(
                BRITISH_LIST,
                timeout=90,
                headers={"x-api-version": "2", "accept": "application/json"},
                params={
                    **middle,
                    "maxDistanceLimit": min(30, int(size / MILE) + 1),
                    "businessTypeId": number,
                    "pageSize": PAGE,
                    "pageNumber": page,
                },
            )
            response.raise_for_status()
            businesses = response.json()["establishments"]
            for business in businesses:
                where, day = (
                    business.get("geocode") or {},
                    real_day((business.get("RatingDate") or "")[:10]),
                )
                lines = [business.get(f"AddressLine{line}") for line in (1, 2, 3)]
                if where.get("latitude"):  # the others are mostly people who cook at home
                    found.append(
                        entry(
                            business["FHRSID"],
                            [business.get("BusinessName")],
                            ", ".join(filter(None, lines)),
                            where["latitude"],
                            where["longitude"],
                            checked=day if day > "2000" else "",
                        )
                    )  # 1901: nobody was there yet
            if len(businesses) < PAGE:
                break
            page += 1
    return found


def read_french(places: list[Place], kind: str, say: Callable[[str], object]) -> list[Entry]:
    middle, size = circle(places)
    found: dict[str, Entry] = {}
    read_french_circle(
        ",".join(FRENCH[kind]),
        middle["latitude"],
        middle["longitude"],
        min(50, size / 1000),
        found,
        say,
    )
    return list(found.values())


def ask_french(
    numbers: str, latitude: float, longitude: float, size: float, page: int
) -> dict[str, Any]:
    """Return one page. Only companies that still exist, but also their shops that are closed."""
    start = time.monotonic()
    question: Question = {
        "lat": latitude,
        "long": longitude,
        "radius": round(size, 2),
        "activite_principale": numbers,
        "page": page,
        "per_page": 25,
        "etat_administratif": "A",
        "minimal": "true",
        "include": "matching_etablissements",
        "limite_matching_etablissements": 100,
    }
    response = api.get(FRENCH_LIST, timeout=60, params=question)
    response.raise_for_status()
    time.sleep(max(0, FRENCH_PAUSE - (time.monotonic() - start)))
    return response.json()


def read_french_circle(
    numbers: str,
    latitude: float,
    longitude: float,
    size: float,
    found: dict[str, Entry],
    say: Callable[[str], object],
) -> None:
    """Read all businesses in a circle.

    Four smaller ones cover a circle that has too many, like Paris.
    """
    say(f"Reading the French company register, {len(found):,} so far")
    first = ask_french(numbers, latitude, longitude, size, 1)
    if first["total_results"] >= FRENCH_LIMIT and size > 1:
        north, east = size / 222, size / 222 / math.cos(math.radians(latitude))
        for up, right in itertools.product((-north, north), (-east, east)):
            read_french_circle(numbers, latitude + up, longitude + right, size * 0.71, found, say)
        return
    keep_french(first, found)
    with ThreadPoolExecutor(FRENCH_WORKERS) as pool:
        pages = range(2, first["total_pages"] + 1)
        for start in range(0, len(pages), 20):  # a few at a time, so Stop works
            for answer in pool.map(
                lambda page: ask_french(numbers, latitude, longitude, size, page),
                pages[start : start + 20],
            ):
                keep_french(answer, found)
            say(f"Reading the French company register, {len(found):,} so far")


def keep_french(answer: dict[str, Any], found: dict[str, Entry]) -> None:
    for company in answer["results"]:
        person = str(company.get("nature_juridique", "")).startswith("1")
        for shop in company.get("matching_etablissements") or []:
            names = [*(shop.get("liste_enseignes") or []), shop.get("nom_commercial")]
            if not person:  # a business, not a person: the name of its owner is not read
                names += [company.get("nom_raison_sociale"), company.get("sigle")]
            closed = (
                (real_day(shop.get("date_fermeture") or "") or "unknown")
                if shop.get("etat_administratif") == "F"
                else ""
            )
            if any(names):
                found[shop["siret"]] = entry(
                    shop["siret"],
                    names,
                    re.sub(r" \d{5} .*", "", shop.get("adresse") or ""),
                    shop.get("latitude"),
                    shop.get("longitude"),
                    postcode=shop.get("code_postal") or "",
                    closed=closed,
                )


def read_danish(places: list[Place], kind: str, say: Callable[[str], object]) -> list[Entry]:
    response = api.get(DANISH_LIST, timeout=300)
    response.raise_for_status()
    found = []
    # One line after the other, because the whole file at once needs more than half a gigabyte of
    # memory
    for _, row in ElementTree.iterparse(io.BytesIO(response.content)):
        if row.find("ID_nummer") is None:
            continue
        business = {cell.tag: (cell.text or "").strip() for cell in row}
        row.clear()
        if business.get("Virksomhedstype") == "Detail":  # not the wholesalers
            day = re.match(
                r"(\d\d)/(\d\d)/(\d{4})", business.get("Seneste_kontrol_dato", "")
            )  # the month comes first
            found.append(
                entry(
                    business["ID_nummer"],
                    [business.get("Virksomhed")],
                    business.get("Adresse", ""),
                    postcode=business.get("Postnummer", ""),
                    town=business.get("By", ""),
                    checked=real_day(f"{day[3]}-{day[1]}-{day[2]}") if day else "",
                    no_ads=business.get("Reklamebeskyttelse") == "1",
                )
            )
    return found


def read_norwegian(places: list[Place], kind: str, say: Callable[[str], object]) -> list[Entry]:
    response = api.get(NORWEGIAN_LIST, timeout=300)
    response.raise_for_status()
    found: dict[str, Entry] = {}
    for inspection in csv.DictReader(
        io.StringIO(response.content.decode("utf-8-sig"), newline=""), delimiter=";", restval=""
    ):  # a short line must not stop the others
        number, text = inspection["tilsynsobjektid"], inspection["dato"]  # 20112026
        day = real_day(f"{text[4:]}-{text[2:4]}-{text[:2]}")
        if number not in found or day > found[number]["checked"]:
            found[number] = entry(
                number,
                [inspection["navn"]],
                inspection["adrlinje1"],
                postcode=inspection["postnr"],
                town=inspection["poststed"],
                checked=day,
            )
    return list(found.values())


def read_new_york(places: list[Place], kind: str, say: Callable[[str], object]) -> list[Entry]:
    """Read the restaurants, cafes and bars that are active now.

    The list has a line for every visit. Its phone numbers are not used: on 29 websites with a
    number, 10 had another one, so it can be the private number of the owner.
    """
    fields = ["dba", "building", "street", "zipcode", "latitude", "longitude"]
    latest = [f"max({field}) as {field}" for field in [*fields, "inspection_date"]]
    question: Question = {
        "$select": ", ".join(["camis", *latest]),
        "$group": "camis",
        "$limit": 60_000,
    }
    response = api.get(NEW_YORK_LIST, timeout=300, params=question)
    response.raise_for_status()
    found = []
    for business in response.json():
        day = real_day(business.get("inspection_date", "")[:10])
        found.append(
            entry(
                business["camis"],
                [business.get("dba")],
                f"{business.get('building', '')} {business.get('street', '')}".strip(),
                business.get("latitude"),
                business.get("longitude"),
                postcode=business.get("zipcode", ""),
                checked=day if day > "2000" else "",  # 1900: nobody was there yet
            )
        )
    return [one for one in found if one["latitude"]]  # 0 means that the position is unknown


def register_of(city: Mapping[str, Any]) -> "Register | None":
    """Return the official list for a city. In the USA, only New York has one here."""
    if city["country"] == "us" and city["full_name"].split(",")[0].casefold() not in NEW_YORK:
        return None
    if city["country"] == "us" and "New York" not in city["full_name"]:
        return None  # Brooklyn, Connecticut
    return REGISTERS.get(city["country"])


@dataclass(frozen=True)
class Register:
    name: str
    kinds: frozenset[str]
    read: Callable
    one_file: bool = False  # the same for every city
    complete: bool = False  # what is not in this list is probably closed


REGISTERS = {
    "gb": Register(
        "the official UK food register", frozenset(FOOD | {"hotel"}), read_british, complete=True
    ),
    "fr": Register("the French company register", frozenset(FRENCH), read_french),
    "dk": Register(
        "the Danish food register", frozenset(FOOD | {"hotel"}), read_danish, one_file=True
    ),
    "us": Register(
        "the food register of New York City",
        frozenset({"bar", "cafe", "restaurant"}),
        read_new_york,
        one_file=True,
    ),
    "no": Register(
        "the Norwegian food register",
        frozenset(FOOD | {"hotel"}),
        read_norwegian,
        one_file=True,
    ),
}
