"""Find all businesses of one kind in a city and save them to Excel, CSV and a web page.

Run: python finder.py Berlin dentist
"""
import argparse
import io
import re
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

import requests

import overture
from check import NOT_CHECKED, simple, simple_street
from emails import map_email, visit_all
from export import save_csv, save_excel, save_html
from places import KINDS, border, fill, find_cities, find_places, is_clear, meters, parse_place
from storage import check_name, known_check, open_db, remember, save

DETAILS = {"Address": "address", "Phone": "phone", "Website": "website", "Email": "email",
           "Opening hours": "opening_hours"}


def drop_repeats(places):
    """The map often has a business twice: as a point and as a building. Keep one, with the details of both.

    The same business means the same name, and the same address or less than 60 meters apart. The doctors
    of one practice have different names, so they need the same address and the same phone or website.
    """
    kept: list[dict] = []
    known: dict[str, list[dict]] = {}  # name, phone or website -> the rows that have it
    for place in places:
        name, contacts = simple(place["name"]), list(overture.keys(place))
        address = simple_street(place["address"]) if re.search(r"\d", place["address"]) else ""
        same = next((other for other in known.get(name, []) if meters(place, other) < 60
                     or (place["address"] and simple(place["address"]) == simple(other["address"]))), None)
        if not same and address:
            same = next((other for key in contacts for other in known.get(key, [])
                         if simple_street(other["address"]) == address), None)
        if same:
            fill(same, place)
            if name not in map(simple, [same["name"], *same["other_names"]]):
                same["other_names"] = [*same["other_names"], place["name"]]
        else:
            same = {**place, "other_names": []}
            kept.append(same)
        for key in {name, *contacts}:
            known.setdefault(key, []).append(same)
    return kept


def check_websites(db, places, visit_websites=True):
    """Compare every business with its website: find the email, and check the phone and the address."""
    known = {id(place): known_check(db, place) for place in places if place["website"]}
    new: dict[str, list[dict]] = {}
    for place in places:
        if place["website"] and not known[id(place)]:
            new.setdefault(place["website"], []).append(place)
    if visit_websites and new:
        print(f"Checking {len(new)} websites, this takes about {len(new) // 60 + 1} min. "
              "You can stop with Ctrl+C and continue later.")
        for number, (website, results) in enumerate(visit_all(new), start=1):
            for place, result in zip(new[website], results, strict=True):
                save(db, check_name(place), result)  # at once, so stopping loses nothing
                known[id(place)] = known_check(db, place)
            if number % 50 == 0 or number == len(new):
                print(f"  {number} of {len(new)}")
    for place in places:
        nothing = "website not visited" if place["website"] else "no website known"
        result, when = known.get(id(place)) or ({"note": nothing, "remarks": [], "read": False}, "")
        place["email"] = map_email(place["map_email"])
        for field in "email", "phone", "address":
            place[f"{field}_status"] = NOT_CHECKED if place[field] else ""
        place.update(result)
        place["checked_on"] = when[:10] if result["read"] else ""
        place["note"] = "" if place["email"] else result["note"]
        names = [f"also called {', '.join(place['other_names'])}"] if place["other_names"] else []
        place["remarks"] = "; ".join(names + place["remarks"])


def summarize(title, places):
    """Count what the report shows."""
    return {
        "title": title,
        "businesses": len(places),
        "filled": [(name, sum(bool(place[field]) for place in places)) for name, field in DETAILS.items()],
        "checks": [(name, Counter(place[f"{name.lower()}_status"] for place in places if place[name.lower()])
                    .most_common()) for name in ("Address", "Phone", "Email")],
        "reasons": Counter(place["note"] for place in places if place["note"]).most_common(),
    }


def report(summary):
    """Return the summary as text."""
    lines = [f"  {name}: {count} ({count / summary['businesses']:.0%})" for name, count in summary["filled"]]
    lines.append("How sure the details are:")
    lines += [f"  {name} {status}: {count}" for name, counts in summary["checks"] for status, count in counts]
    if summary["reasons"]:
        lines.append("Why there is no email:")
        lines += [f"  {reason}: {count}" for reason, count in summary["reasons"]]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Find all businesses of one kind in a city",
                                     epilog="Kinds: " + ", ".join(KINDS))
    parser.add_argument("city", help='for example Berlin, or "Bristol, UK"')
    parser.add_argument("kind", nargs="?", help='for example dentist or "car repair"')
    parser.add_argument("--tag", action="append", metavar="KEY=VALUE",
                        help="any other kind from the map, for example shop=toys (see wiki.openstreetmap.org)")
    parser.add_argument("--overture", action="store_true",
                        help="also search Overture Maps: many more businesses, but less certain ones too")
    parser.add_argument("--no-websites", action="store_true", help="only use the map, visit no websites")
    parser.add_argument("--limit", type=int, help="only the first LIMIT businesses, for a quick try")
    args = parser.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")  # a rare letter must not stop the program on Windows
    kind = " ".join((args.kind or "").lower().replace("_", " ").split())
    if not args.tag and kind not in KINDS:
        parser.error(f"choose a kind: {', '.join(KINDS)}\nor use --tag, for example --tag shop=toys")
    if args.overture and args.tag:
        parser.error("--overture only works with a kind from the list, not with --tag")
    tags = args.tag or KINDS[kind]
    kind = kind or tags[0].split("=")[-1].replace("_", " ")

    with closing(open_db("finder.db")) as db:
        try:
            cities = remember(db, f"cities {args.city.casefold()}", lambda: find_cities(args.city), days=30)
            if not cities:
                sys.exit(f"Cannot find a city called {args.city}")
            others = "".join(f"\n  {city['full_name']}" for city in cities[1:6])
            if not is_clear(cities, args.city):
                sys.exit(f"Which one? Add the region or country, or copy a line:\n  {cities[0]['full_name']}{others}")
            city = cities[0]
            print(f"City: {city['full_name']}")
            if others:
                print(f"Not these places with the same name:{others}")
            if city["inside"].startswith("around"):
                print("The map has no border for this city, so the search covers 10 km around its center")
            found = remember(db, f"places {city['inside']} {' '.join(tags)}",
                             lambda: find_places(city["inside"], tags), days=7)
        except requests.RequestException as problem:
            sys.exit(f"OpenStreetMap is busy or not reachable, try again in a few minutes: {problem}")
        except ValueError as problem:
            sys.exit(f"The search did not work: {problem}")
        more = []
        if args.overture:
            print("Reading Overture Maps, this takes a minute or two the first time")
            try:
                more = remember(db, f"overture {city['inside']} {kind}",
                                lambda: overture.find_more(kind, border(city["inside"]), city["name"]), days=30)
            except (requests.RequestException, ValueError) as problem:
                print(f"Going on without Overture: {problem}")
        places, unnamed = [], 0
        for element in found:
            try:
                places.append(parse_place(element, city["name"], city["country"]))
            except (KeyError, TypeError, ValueError):
                unnamed += 1  # one incomplete place must not stop the others
        unique = drop_repeats(places)
        print(f"On the map: {len(found)}. Skipped: {unnamed} without a name, {len(places) - len(unique)} repeated")
        if more:
            before = len(unique)
            unique = drop_repeats(overture.merge(unique, more))
            print(f"From Overture: {len(more)}. New: {len(unique) - before}, the others were already there")
        unique = sorted(unique, key=lambda place: simple(place["name"]))[:args.limit]
        for place in unique:
            place["kind"] = kind
        if not unique:
            sys.exit("Nothing to save")
        try:
            check_websites(db, unique, not args.no_websites)
        except KeyboardInterrupt:
            print("Stopped. Saving what is ready, run the same command to continue.")
            check_websites(db, unique, visit_websites=False)

    summary = summarize(f"{kind.capitalize()} in {city['name']}, {city['country_name']}", unique)
    folder = Path("results")
    folder.mkdir(exist_ok=True)
    name = folder / f"{simple(city['name'])}-{kind}".replace(" ", "-")
    try:
        save_excel(unique, summary, f"{name}.xlsx")
        save_csv(unique, f"{name}.csv")
        save_html(unique, summary, f"{name}.html")
    except PermissionError as error:
        sys.exit(f"Cannot write {error.filename}. Close it in Excel and run again.")
    print(f"Saved {len(unique)} businesses to {name}.xlsx, .csv and .html")
    print(report(summary))


if __name__ == "__main__":
    main()
