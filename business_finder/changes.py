"""Compare a search with the one before: what is new, what closed and whose website changed."""

from collections.abc import Callable
from typing import Any

from business_finder.rows import Place
from business_finder.trust import OPEN, UNSURE, trust

DOES_NOT_WORK = {"gone", "broken", "no real website"}
WORKS = {"needs work", "small fixes", "no problem found"}
NO_WEBSITE = {"no website known", "only on another platform"}
# The groups on the page, in this order
GROUPS = {
    "new": "New in this list",
    "stopped": "The website stopped working",
    "website": "Has a website now",
    "works": "The website works again",
    "closed": "May be closed now",
    "left": "Not in this list any more",
}


def snapshot(places: list[Place]) -> list[dict[str, Any]]:
    """Keep what is needed to compare later. The rest of the old list is not saved twice."""
    return [
        {
            "id": place["id"],
            "name": place["name"],
            "phone": place["phone"],
            "website": place["website"],
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "website_check": place["website_check"],
            "open": "closed" if place.get("closed") else trust(place)[0],
        }
        for place in places
    ]


def what_changed(old: dict[str, Any], new: dict[str, Any]) -> str:
    """Return the group of a business that is in both lists, or "" if nothing important changed."""
    before, now = old["website_check"], new["website_check"]
    was_open = old["open"] in (OPEN, "probably open")
    if new["open"] == "closed" and old["open"] != "closed":
        return "closed"
    if was_open and new["open"] == UNSURE:
        return "closed"
    if before in WORKS and now in DOES_NOT_WORK:
        return "stopped"
    if before in NO_WEBSITE and now in WORKS:
        return "website"
    if before in DOES_NOT_WORK and now in WORKS:
        return "works"
    return ""


def compare(
    before: list[dict[str, Any]], places: list[Place], find: Callable[[Any], Any]
) -> list[dict[str, str]]:
    """Return the changes, each with its group, the id and the name of the business.

    find() looks for a business in the list from before, also if it has another id now.
    """
    found, changes = set(), []
    for new in snapshot(places):
        old = find(new)
        if old:
            found.add(old["id"])
        group = what_changed(old, new) if old else "new"
        if group:
            changes.append({"group": group, "id": new["id"], "name": new["name"]})
    changes += [
        {"group": "left", "id": "", "name": old["name"]}
        for old in before
        if old["id"] not in found and old["open"] != "closed"
    ]
    order = list(GROUPS)
    return sorted(changes, key=lambda one: (order.index(one["group"]), one["name"].casefold()))
