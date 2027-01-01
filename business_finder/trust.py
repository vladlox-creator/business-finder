"""Say how sure it is that a business is open, and why.

I compared 838 cafes, restaurants and bars in three UK cities with the official list of food businesses. If their own
website shows the same address, 92% were in it. If two map sources know them, 71%. If only one does, 49%.
"""
import re
from datetime import date

from business_finder.check import CONFIRMED, is_shown, simple_street, simplify
from business_finder.overture import finder_for, likeness
from business_finder.places import meters
from business_finder.web import api
from business_finder.words import GENERAL_WORDS, NOT_A_NAME

OPEN, PROBABLY, UNSURE = "confirmed open", "probably open", "not sure"
RANK = (OPEN, PROBABLY, "", UNSURE)

# Every food business in the UK must be in this list: https://ratings.food.gov.uk/open-data
REGISTER = "https://api.ratings.food.gov.uk/Establishments"
FOOD = {"bakery", "bar", "cafe", "restaurant"}
REGISTERED = FOOD | {"hotel"}  # a hotel without a restaurant is not in the list, so there it is only a good sign
# Restaurants, shops, takeaways, bars, hotels, other caterers, vans and producers. Without schools and hospitals
TYPES = (1, 4613, 7839, 7841, 7842, 7843, 7844, 7846)
PAGE = 5000
MILE = 1609


def read_register(places):
    """Return the official food businesses around these places."""
    middle = {name: (min(place[name] for place in places) + max(place[name] for place in places)) / 2
              for name in ("latitude", "longitude")}
    miles = min(30, int(max(meters(middle, place) for place in places) / MILE) + 1)
    found = []
    for kind in TYPES:
        page = 1
        while True:
            response = api.get(REGISTER, timeout=90, headers={"x-api-version": "2", "accept": "application/json"},
                               params={**middle, "maxDistanceLimit": miles, "businessTypeId": kind, "pageSize": PAGE,
                                       "pageNumber": page})
            response.raise_for_status()
            some = response.json()["establishments"]
            found += map(parse_entry, some)
            if len(some) < PAGE:
                break
            page += 1
    return [entry for entry in found if entry]


def parse_entry(entry):
    where = entry.get("geocode") or {}
    if not (where.get("latitude") and where.get("longitude") and entry.get("BusinessName")):
        return None
    day = (entry.get("RatingDate") or "")[:10]
    return {"id": str(entry["FHRSID"]), "name": entry["BusinessName"], "phone": "", "website": "",
            "address": ", ".join(filter(None, (entry.get(f"AddressLine{line}") for line in (1, 2, 3)))),
            "latitude": float(where["latitude"]), "longitude": float(where["longitude"]),
            "checked": day if day > "2000" else ""}  # 1901 means that nobody was there yet


def is_same_name(name, other, city):
    """At one address, much less is enough: Cafe #9 is Cafe No. 9, and Daff is Daffodil."""
    def words(text):
        return [word for word in simplify(re.sub("['’`]", "", text)).split()
                if word not in GENERAL_WORDS | NOT_A_NAME and word not in simplify(city).split()]
    one, two = words(name), words(other)
    return any(a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))) for a in one for b in two)


def look_up(places, register, city):
    """Write into every place what the official list says: the entry, or who else is at this address."""
    candidates = finder_for(register)
    for place in places:
        street = simple_street(place["address"].split(",")[0])
        street = street if any(map(str.isdigit, street)) else ""
        same, others = [], []
        for entry in candidates(place):
            if (away := meters(place, entry)) > 300:
                continue
            like = likeness(place["name"], entry["name"], city)
            here = bool(street) and is_shown(street, simple_street(entry["address"]))
            if like == 3 or (like and away < 120) or (here and is_same_name(place["name"], entry["name"], city)):
                same.append((like, here, -away, entry["id"], entry))
            elif here:
                others.append(entry["name"])
        if same:
            entry = max(same)[-1]
            place["register"] = {"id": entry["id"], "checked": entry["checked"]}
        else:
            place["register"] = {"other": min(others, default="")}


def trust(place):
    """Return how sure it is that a business is open, and the reason. An old list does not say it: then it is empty."""
    if place.get("closed"):
        return "", ""
    register = place.get("register") or {}
    if "id" in register:
        day = register["checked"]
        return OPEN, "It is in the official UK food register" + (
            f", and the last inspection was in {date.fromisoformat(day):%B %Y}" if day else "")
    if register.get("other") and place.get("kind") in FOOD:  # an old website can stay online for years
        return UNSURE, f"The official UK food register has {register['other']} at this address"
    missing = bool(register) and place.get("kind") in FOOD
    if place["address_status"] == CONFIRMED:
        proof = "Its own website shows the same address"
        return (PROBABLY, f"{proof}, but it is not in the official UK food register") if missing else (OPEN, proof)
    if missing:
        return UNSURE, "It is not in the official UK food register"
    if place["phone_status"] == CONFIRMED:
        return PROBABLY, "Its own website shows the same phone"
    if place.get("on_both_maps") is None:
        return "", ""
    edited = f", last edited in {place['edited'][:4]}" if place.get("edited") else ""
    if place["on_both_maps"]:
        return PROBABLY, f"Two map sources know it{edited}"
    return UNSURE, f"Only one map source knows it{edited}"
