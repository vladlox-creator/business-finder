"""Say how sure it is that a business is open, and why.

I compared 838 cafes, restaurants and bars in three UK cities with the official list of food
businesses. If their own website shows the same address, 92% were in it. If two map sources know
them, 71%. If only one does, 49%.
"""

import itertools
import re
from collections.abc import Callable, Iterable
from datetime import date

from business_finder.check import CONFIRMED, is_shown, simple_street, simplify
from business_finder.overture import likeness
from business_finder.places import meters
from business_finder.registers import FOOD, REGISTERS
from business_finder.rows import Entry, Place
from business_finder.words import FOOD_WORDS, GENERAL_WORDS, NOT_A_NAME

OPEN, PROBABLY, UNSURE = "confirmed open", "probably open", "not sure"
RANK = (OPEN, PROBABLY, "", UNSURE)


def is_same_name(name: str, other: str, city: str) -> bool:
    """At one address, much less is enough: Cafe #9 is Cafe No. 9, and Daff is Daffodil.

    One word that says something about the business, or two that many others have too: Chicken Shack
    is fine.
    """

    def words(text):
        return {
            word
            for word in simplify(re.sub("['’`]", "", text)).split()
            if word not in GENERAL_WORDS | NOT_A_NAME
            and word not in simplify(city).split()
            and (len(word) > 1 or word.isdigit())
        }

    common = set()
    for one, two in itertools.product(words(name), words(other)):
        if one == two or (
            min(len(one), len(two)) >= 4 and (one.startswith(two) or two.startswith(one))
        ):
            if not {one, two} & FOOD_WORDS:
                return True
            common.add(one)
    return len(common) > 1


def house(address: str) -> str:
    """Ny Banegårdsgade 53, st. tv. is in the house Ny Banegårdsgade 53."""
    street = simple_street(address.split(",")[0])
    found = re.match(r"\D+ \d+\w?\b", street)
    return found[0] if found else street


def finder_of(register: list[Entry]) -> Callable[[Place], Iterable[Entry]]:
    """Return a function that lists the entries that could be a business.

    Near it, or with its street or name.
    """
    known: dict[tuple, list[Entry]] = {}
    for entry in register:
        signs: list[tuple] = [("name", simplify(name)) for name in entry["names"]]
        if entry["latitude"] is None or entry["longitude"] is None:
            signs += [("street", house(entry["address"]))]
        else:
            signs += [(round(entry["latitude"], 2), round(entry["longitude"], 2))]
        for sign in signs:
            known.setdefault(sign, []).append(entry)

    def candidates(place):
        north, east = round(place["latitude"], 2), round(place["longitude"], 2)
        steps = itertools.product((-0.01, 0, 0.01), repeat=2)
        signs: list[tuple] = [(round(north + up, 2), round(east + right, 2)) for up, right in steps]
        signs += [("name", simplify(place["name"])), ("street", house(place["address"]))]
        return {entry["id"]: entry for sign in signs for entry in known.get(sign, ())}.values()

    return candidates


def look_up(places: list[Place], register: list[Entry], city: str) -> None:
    """Write into every place what the official list says.

    The entry, or who else is at this address.
    """
    candidates = finder_of(register)
    for place in places:
        street = simple_street(place["address"].split(",")[0])
        street = street if any(map(str.isdigit, street)) else ""
        same, others = [], []
        for entry in candidates(place):
            away = 0 if entry["latitude"] is None else meters(place, entry)
            if away > 300 or not entry["names"]:  # first, because comparing names takes much longer
                continue
            here = bool(street) and is_shown(street, simple_street(entry["address"]), city)
            like = max(likeness(place["name"], name, city) for name in entry["names"])
            if entry["latitude"] is not None:
                enough = like == 3 or (like and away < 120)
            else:  # without a position, the postcode or the town must be the same
                postcode = bool(place["postcode"]) and place["postcode"] == entry["postcode"]
                town = simplify(entry["town"])  # Aarhus C is a part of Aarhus
                if not postcode and not any(
                    town.startswith(simplify(name)) for name in (city, place["city"]) if name
                ):
                    continue
                enough = like == 3 and (postcode or here)
            if enough or (
                here and any(is_same_name(place["name"], name, city) for name in entry["names"])
            ):
                same.append((not entry["closed"], like, here, -away, entry["id"], entry))
            elif here and not entry["closed"]:
                others.append(entry["names"][0])
        if same:
            entry = max(same)[-1]
            place["register"] = {
                name: entry[name] for name in ("id", "checked", "closed", "no_ads")
            }
        else:
            place["register"] = {"other": min(others, default="")}


def month(text: str) -> str:
    """2026-05-03 becomes May 2026. An old list can have a day that does not exist."""
    try:
        return f"{date.fromisoformat(text):%B %Y}"
    except ValueError:
        return ""


def capital(text: str) -> str:
    """Start with a capital letter and change nothing else."""
    return text[0].upper() + text[1:]


def trust(place: Place) -> tuple[str, str]:
    """Return how sure it is that a business is open, and the reason.

    An old list does not say it: then it is empty.
    """
    if place.get("closed"):
        return "", ""
    found = place.get("register") or {}
    official = REGISTERS.get(place.get("country") or "gb", REGISTERS["gb"])
    closed = found.get("closed", "")
    # Somebody changed it on the map after that: then it has a new owner, with a new number
    day_is_unknown = not month(closed)
    has_new_owner = (place.get("edited") or "") >= closed
    if closed and (day_is_unknown or has_new_owner):
        found, closed = {}, ""
    if "id" in found and not closed:
        checked = month(found.get("checked", ""))
        return OPEN, f"It is in {official.name}" + (
            f", and the last inspection was in {checked}" if checked else ""
        )
    complete = bool(found) and "id" not in found and official.complete and place.get("kind") in FOOD
    if complete and found.get("other"):  # an old website can stay online for years
        return UNSURE, capital(f"{official.name} has {found['other']} at this address")
    doubt = ""
    if closed:
        doubt = f"{official.name} says that it closed in {month(closed)}"
    elif complete:
        doubt = f"it is not in {official.name}"
    if place["address_status"] == CONFIRMED:
        proof = "Its own website shows the same address"
        return (PROBABLY, f"{proof}, but {doubt}") if doubt else (OPEN, proof)
    if doubt:
        return UNSURE, capital(doubt)
    if place["phone_status"] == CONFIRMED:
        return PROBABLY, "Its own website shows the same phone"
    if place.get("on_both_maps") is None:
        return "", ""
    edited = f", last edited in {place['edited'][:4]}" if place.get("edited") else ""
    if place["on_both_maps"]:
        return PROBABLY, f"Two map sources know it{edited}"
    return UNSURE, f"Only one map source knows it{edited}"


def no_ads(place: Place) -> bool:
    """Danish companies can say in the register that they want no advertising."""
    return bool((place.get("register") or {}).get("no_ads"))
