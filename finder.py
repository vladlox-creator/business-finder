"""Find all businesses of one kind in a city and save them to Excel, CSV and a web page.

Run: python finder.py Berlin dentist
"""
import argparse
import io
import re
import sys
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path

import requests

import overture
from emails import map_email, visit_all
from export import save_csv, save_excel, save_html
from places import KINDS, border, fill, find_cities, find_places, is_clear, meters, parse_place
from storage import known_websites, open_db, remember, save_website

DETAILS = {"Address": "address", "Phone": "phone", "Website": "website", "Email": "email",
           "Opening hours": "opening_hours"}


def simple(text):
    """Make texts comparable: "Café Müller" and "cafe muller" become the same."""
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"\w+", "".join(letter for letter in text if not unicodedata.combining(letter))))


def drop_repeats(places):
    """The map often has a business twice: as a point and as a building. Keep one, with the details of both.

    The same business means the same name, and the same address or less than 60 meters apart.
    """
    kept: dict[str, list[dict]] = {}
    for place in places:
        others = kept.setdefault(simple(place["name"]), [])
        for other in others:
            same_address = place["address"] and simple(place["address"]) == simple(other["address"])
            if same_address or meters(place, other) < 60:
                fill(other, place)
                break
        else:
            others.append(dict(place))
    return [place for group in kept.values() for place in group]


def add_emails(db, places, visit_websites=True):
    """Take the email from the map, or look for it on the website. Say why if there is none."""
    known = known_websites(db)
    for place in places:
        place["email"] = map_email(place["map_email"])
        place["email_from"] = "map" if place["email"] else ""
        place["note"] = ""
    missing = [place for place in places if not place["email"]]
    websites = dict.fromkeys(place["website"] for place in missing if place["website"])
    new = [website for website in websites if website not in known]
    if visit_websites and new:
        print(f"Looking for emails on {len(new)} websites, this takes about {len(new) // 90 + 1} minutes. "
              "You can stop with Ctrl+C and continue later.")
        for number, (website, email, note) in enumerate(visit_all(new), start=1):
            save_website(db, website, email, note)  # at once, so stopping loses nothing
            known[website] = (email, note)
            if number % 50 == 0 or number == len(new):
                print(f"  {number} of {len(new)}")
    for place in missing:
        if not place["website"]:
            place["note"] = "no website known"
        elif place["website"] in known:
            place["email"], place["note"] = known[place["website"]]
            place["email_from"] = "website" if place["email"] else ""
        else:
            place["note"] = "website not visited"


def summarize(title, places):
    """Count what the report shows."""
    return {
        "title": title,
        "businesses": len(places),
        "filled": [(name, sum(bool(place[field]) for place in places)) for name, field in DETAILS.items()],
        "reasons": Counter(place["note"] for place in places if place["note"]).most_common(),
    }


def report(summary):
    """Return the summary as text."""
    lines = [f"  {name}: {count} ({count / summary['businesses']:.0%})" for name, count in summary["filled"]]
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
        if not unique:
            sys.exit("Nothing to save")
        try:
            add_emails(db, unique, not args.no_websites)
        except KeyboardInterrupt:
            print("Stopped. Saving what is ready, run the same command to continue.")
            add_emails(db, unique, visit_websites=False)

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
