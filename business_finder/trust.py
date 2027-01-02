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


def is_same_town(place: Place, line: Entry, city: str) -> bool:
    """Aarhus C is a part of Aarhus."""
    town = simplify(line["town"])
    return has_same_postcode(place, line) or any(
        town.startswith(simplify(name)) for name in (city, place["city"]) if name
    )


def has_same_postcode(place: Place, line: Entry) -> bool:
    return bool(place["postcode"]) and place["postcode"] == line["postcode"]


def compare(
    place: Place, street: str, line: Entry, city: str
) -> tuple[bool, bool, int, float] | None:
    """Compare a business with one line of an official list.

    Return if it is the same business, if the address is the same, how similar the names are and
    the meters between them. None means that it is too far away.
    """
    has_position = line["latitude"] is not None
    away = meters(place, line) if has_position else 0
    if away > 300 or not line["names"]:  # first, because comparing names takes much longer
        return None
    if not has_position and not is_same_town(place, line, city):
        return None

    has_number = any(map(str.isdigit, street))
    here = has_number and is_shown(street, simple_street(line["address"]), city)
    like = max(likeness(place["name"], name, city) for name in line["names"])
    if here and any(is_same_name(place["name"], name, city) for name in line["names"]):
        same = True
    elif has_position:
        same = like == 3 or (like > 0 and away < 120)
    else:
        same = like == 3 and (here or has_same_postcode(place, line))
    return same, here, like, away


def look_up(places: list[Place], register: list[Entry], city: str) -> None:
    """Write into every place what the official list says.

    The entry, or who else is at this address.
    """
    candidates = finder_of(register)
    for place in places:
        street = simple_street(place["address"].split(",")[0])
        found, others = [], []
        for line in candidates(place):
            result = compare(place, street, line, city)
            if not result:
                continue
            same, here, like, away = result
            if same:
                # The best one is open, and has the most similar name, the same address, and is close
                found.append((not line["closed"], like, here, -away, line["id"], line))
            elif here and not line["closed"]:
                others.append(line["names"][0])
        if found:
            best = max(found, key=lambda one: one[:5])[-1]
            place["register"] = {
                "id": best["id"],
                "checked": best["checked"],
                "closed": best["closed"],
                "no_ads": best["no_ads"],
            }
        else:
            place["register"] = {"other": min(others, default="")}


def month(text: str) -> str:
    """2026-05-03 becomes May 2026. An old list can have a day that does not exist."""
    try:
        return f"{date.fromisoformat(text):%B %Y}"
    except ValueError:
        return ""


def has_contact(place: Place) -> bool:
    """In nine UK cities, 77% of these businesses were in the register, and only 45% of the others."""
    names = ("phone", "website", "map_facebook", "map_instagram")
    return any(place.get(name) for name in names)


def is_recent(place: Place, years: int = 3) -> bool:
    """Somebody changed it on the map in the last years."""
    return int((place.get("edited") or "0")[:4]) >= date.today().year - years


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
    if has_contact(place) and is_recent(place):
        return PROBABLY, f"Only one map source knows it, but with contact details{edited}"
    return UNSURE, f"Only one map source knows it{edited}"


def no_ads(place: Place) -> bool:
    """Danish companies can say in the register that they want no advertising."""
    return bool((place.get("register") or {}).get("no_ads"))
