"""Find all businesses of one kind in a city and save them to Excel, CSV and a web page.

Run: python finder.py Berlin dentist
"""

import argparse
import io
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import closing
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from xml.etree import ElementTree

import requests

from business_finder import guess, overture, trust
from business_finder.check import (
    CONFIRMED,
    LIST_ONLY,
    MAP_ONLY,
    NOT_CHECKED,
    simple_street,
    simplify,
)
from business_finder.emails import main_domain, map_email, website_of
from business_finder.export import save_csv, save_excel, save_html, save_json
from business_finder.ownlist import list_title, read_list
from business_finder.places import (
    KINDS,
    border,
    fill_empty_cells,
    find_cities,
    find_places,
    is_clear,
    is_former,
    meters,
    nearest_addresses,
    parse_place,
    split_cities,
    title_of,
)
from business_finder.registers import register_of
from business_finder.rows import City, Place, Result, is_own
from business_finder.score import NOT_READ, OPENED, by_group, rate
from business_finder.storage import (
    check_name,
    forget_old,
    known_check,
    open_db,
    remember,
    save,
    saved,
)
from business_finder.tech import is_old, newest_wordpress
from business_finder.timing import estimate, in_words
from business_finder.websites import SOCIAL, not_read, visit_all
from business_finder.words import BUSINESS_PARTS, BUSINESS_WORDS, is_directory

DETAILS = {
    "Address": "address",
    "Phone": "phone",
    "Website": "website",
    "Email": "email",
    "Opening hours": "opening_hours",
}


class SearchError(Exception):
    """The search cannot go on. The text is for the person who searches."""

    def __init__(self, text: str, cities: Sequence[str] = ()) -> None:
        super().__init__(text)
        self.cities = cities  # what to choose from, if the name of the city was not clear


def drop_repeats(places: list[Place]) -> list[Place]:
    """Keep one row for a business that is twice on the map, with the details of both.

    The same business means the same name, and the same address or less than 60 meters apart. The
    doctors of one practice have different names, so they need the same address and the same phone
    or website.
    """
    kept: list[Place] = []
    known: dict[str, list[Place]] = {}  # name, phone or website -> the rows that have it
    for place in places:
        name, contacts = simplify(place["name"]), list(overture.keys(place))
        address = simple_street(place["address"]) if re.search(r"\d", place["address"]) else ""
        same = next(
            (
                other
                for other in known.get(name, [])
                if meters(place, other) < 60
                or (place["address"] and simplify(place["address"]) == simplify(other["address"]))
            ),
            None,
        )
        if not same and address:
            same = next(
                (
                    other
                    for key in contacts
                    for other in known.get(key, [])
                    if simple_street(other["address"]) == address
                ),
                None,
            )
        if same:
            fill_empty_cells(same, place)
            if name not in map(simplify, [same["name"], *same["other_names"]]):
                same["other_names"] = [*same["other_names"], place["name"]]
        else:
            same = {**place, "other_names": []}
            kept.append(same)
        for key in {name, *contacts}:
            known.setdefault(key, []).append(same)
    return kept


def is_general(name: str) -> bool:
    """Zahnarztpraxis or Hotel Restaurant: a kind of business, not the name of one."""
    return all(
        word in BUSINESS_WORDS or any(part in word for part in BUSINESS_PARTS)
        for word in name.split()
    )


def own_domain(place: Place) -> str:
    host = urlsplit(place["website"]).hostname
    return "" if not host or is_directory(host) else main_domain(host)


def mark_chains(places: list[Place]) -> None:
    """A name with three or more places is a chain, but not a general one.

    Costa Coffee belongs to Costa too: the other words are general, or it has the same website.
    """
    names = Counter(simplify(place["name"]) for place in places)
    chains: dict[str, set[str]] = {}  # name -> its websites
    for place in places:
        name = simplify(place["name"])
        place["chain"] = place["chain"] or (names[name] >= 3 and not is_general(name))
        if place["chain"]:
            chains.setdefault(name, set()).add(own_domain(place))
    for place in places:
        name, domain = simplify(place["name"]), own_domain(place)
        for chain, domains in chains.items():
            if name.startswith(f"{chain} ") and (
                domain in domains if domain else is_general(name.removeprefix(chain))
            ):
                place["chain"] = True


def mark_namesakes(places: list[Place]) -> None:
    """Another place with the same name can have the website that is missing here."""
    websites = {
        simplify(place["name"]): place["website"]
        for place in places
        if place["website_check"]
        in ("needs work", "small fixes", "no problem found", "could not check")
    }
    for place in places:
        name = simplify(place["name"])
        missing = place["website_check"] == "no website known" and not is_general(name)
        place["namesake"] = websites.get(name, "") if missing else ""


def show_progress(number: int, total: int) -> None:
    if number == 0:
        print(
            f"  {total} to go, this takes about {in_words(estimate(total))}. "
            "You can stop with Ctrl+C and continue later."
        )
    elif number % 50 == 0 or number == total:
        print(f"  {number} of {total}")


def is_proved(check: tuple[Result, str] | None) -> bool:
    """A website that we only guessed from the email must show the same email, phone or address."""
    return check is not None and CONFIRMED in [
        check[0].get(f"{field}_status") for field in ("email", "phone", "address")
    ]


def no_news() -> None:
    """Nothing to do while the websites are slow. The app stops here if somebody pressed Stop."""


def ready_ones(results: Iterable[Any], waiting: Callable[[], object]) -> Iterator[Any]:
    """Yield the results, and call waiting() every second in which there is none."""
    for result in results:
        if result:
            yield result
        else:
            waiting()


def find_websites(
    db: sqlite3.Connection,
    places: list[Place],
    progress: Callable[[int, int], object] = show_progress,
    again: bool = False,
    waiting: Callable[[], object] = no_news,
) -> None:
    """Look for the websites that no map knows.

    What was found, and that nothing was found, is remembered.
    """
    missing = [
        place
        for place in places
        if (not place["website"] or overture.has_link_only(place))
        and place.get("country")
        and guess.can_be_proved(place)
        and not is_general(simplify(place["name"]))
    ]
    questions = {
        id(place): "guess 1 "
        + json.dumps([place[key] for key in ("name", "address", "phone", "city")])
        for place in missing
    }
    new = [place for place in missing if again or not saved(db, questions[id(place)], days=30)]
    if new:
        progress(0, len(new))
    for number, (place, found) in enumerate(ready_ones(guess.find_all(new), waiting), start=1):
        website, result = found or ("", None)
        save(db, questions[id(place)], {"website": website})
        if result:  # so this website is not read again
            save(db, check_name({**place, "website": website}), result)
        progress(number, len(new))
    for place in missing:
        if (known := saved(db, questions[id(place)], days=30)) and known[0]["website"]:
            place["website"], place["unsure_website"] = known[0]["website"], False
            place["found_by_name"] = place["website"]


Known = dict[int, tuple[Result, str] | None]  # id of a place -> the check of its website, and when


def try_email_domains(places: list[Place]) -> dict[int, str]:
    """Use the domain of the email as the website, if the map has none or only a social network.

    Return the links from before, because the domain still needs a proof.
    """
    before = {}
    for place in places:
        domain = website_of(place["map_email"])
        host = urlsplit(place["website"]).hostname
        if domain and (not place["website"] or is_directory(host)):
            before[id(place)] = place["website"]
            place["website"] = domain
    return before


def visit_new(
    db: sqlite3.Connection,
    places: list[Place],
    known: Known,
    progress: Callable[[int, int], object],
    waiting: Callable[[], object],
) -> None:
    """Visit the websites that were not checked before, and add the results to the known ones."""
    new: dict[str, list[Place]] = {}
    for place in places:
        if place["website"] and not known[id(place)]:
            new.setdefault(place["website"], []).append(place)
    if not new:
        return
    progress(0, len(new))
    for number, (website, results) in enumerate(ready_ones(visit_all(new), waiting), start=1):
        for place, result in zip(new[website], results, strict=True):
            save(db, check_name(place), result)  # at once, so stopping loses nothing
            known[id(place)] = known_check(db, place)
        progress(number, len(new))


def is_wrong_website(place: Place, check: tuple[Result, str] | None) -> bool:
    """Overture sometimes has the website of somebody else.

    If it does not work, nobody can say whose it was. The name of the business in it is enough.
    """
    if not check or not place.get("unsure_website") or check[0]["read"]:
        return False
    does_not_work = NOT_READ.get(check[0]["note"]) in OPENED
    return does_not_work and not overture.is_own_name(place["website"], place)


def write_check(place: Place, check: tuple[Result, str] | None) -> None:
    """Write into a business what the check of its website found."""
    nothing = "website not visited" if place["website"] else "no website known"
    result, when = check or (not_read(nothing), "")
    place["email"] = map_email(place["map_email"])
    for field in "email", "phone", "address":
        place[f"{field}_status"] = NOT_CHECKED if place[field] else ""  # type: ignore[literal-required]
    place.update(result)  # type: ignore[typeddict-item]
    place.update(rate(result))  # type: ignore[typeddict-item]

    if not place["opening_hours"] and result.get("site_hours"):
        place["opening_hours"] = result["site_hours"]
        place["hours_from_website"] = True
    if place["address"]:
        place["nearest_address"] = ""
    place["contact_form"] = "" if place["email"] else result.get("contact_form", "")
    place["facebook"] = result.get("facebook") or place.get("map_facebook", "")
    place["instagram"] = result.get("instagram") or place.get("map_instagram", "")
    place["note"] = "" if place["email"] else result["note"]
    was_opened = result["read"] or place["website_check"] in OPENED
    place["checked_on"] = when[:10] if was_opened else ""

    remarks = []
    if place["other_names"]:
        remarks.append(f"also called {', '.join(place['other_names'])}")
    # Not if you chose another website after that
    if place["website"] and place.get("found_by_name") == place["website"]:
        remarks.append("no map has this website, but it shows the same phone or address")
    place["remarks"] = "; ".join(remarks + result["remarks"])
    if is_own(place):
        use_words_for_a_list(place)


def use_words_for_a_list(place: Place) -> None:
    """Your own list does not come from a map."""
    for field in "email", "phone", "address":
        if place[f"{field}_status"] == MAP_ONLY:  # type: ignore[literal-required]
            place[f"{field}_status"] = LIST_ONLY  # type: ignore[literal-required]
    place["remarks"] = place["remarks"].replace("the map has the email", "your list has the email")
    place["remarks"] = place["remarks"].replace("no map has this website", "it is not in your list")


def mark_old_versions(db: sqlite3.Connection, places: list[Place]) -> None:
    """Compare every WordPress with the newest one. WordPress is only asked if somebody uses it."""
    with_version = [place for place in places if place.get("version")]
    newest = (remember(db, "wordpress 1", newest_wordpress, days=7) or "") if with_version else ""
    for place in with_version:
        place["old_version"] = is_old(place["version"], newest)


def check_websites(
    db: sqlite3.Connection,
    places: list[Place],
    visit_websites: bool = True,
    progress: Callable[[int, int], object] = show_progress,
    waiting: Callable[[], object] = no_news,
) -> None:
    """Compare every business with its website.

    This finds the email, and checks the phone and the address.
    """
    before = try_email_domains(places)
    known: Known = {id(place): known_check(db, place) for place in places if place["website"]}
    if visit_websites:
        visit_new(db, places, known, progress, waiting)
    for place in places:
        check = known.get(id(place))
        if id(place) in before and not is_proved(check):
            place["website"] = before[id(place)]
            check = (not_read(SOCIAL), "") if place["website"] else None
        if is_wrong_website(place, check):
            place["website"], check = "", None
        write_check(place, check)
    mark_old_versions(db, places)
    mark_namesakes(places)


def summarize(title: str, places: list[Place]) -> dict[str, Any]:
    """Count what the report shows."""
    rows: list[dict[str, Any]] = [dict(place) for place in places]
    return {
        "title": title,
        "businesses": len(places),
        "filled": [
            (name, sum(bool(row[field]) for row in rows)) for name, field in DETAILS.items()
        ],
        "checks": [
            (
                name,
                Counter(
                    row[f"{name.lower()}_status"] for row in rows if row[name.lower()]
                ).most_common(),
            )
            for name in ("Address", "Phone", "Email")
        ],
        "websites": Counter(place["website_check"] for place in places).most_common(),
        "reasons": Counter(place["note"] for place in places if place["note"]).most_common(),
    }


def report(summary: dict[str, Any]) -> str:
    """Return the summary as text."""
    lines = [
        f"  {name}: {count} ({count / summary['businesses']:.0%})"
        for name, count in summary["filled"]
    ]
    lines.append("How sure the details are:")
    lines += [
        f"  {name} {status}: {count}"
        for name, counts in summary["checks"]
        for status, count in counts
    ]
    lines.append("How the websites are:")
    lines += [f"  {check}: {count}" for check, count in summary["websites"]]
    if summary["reasons"]:
        lines.append("Why there is no email:")
        lines += [f"  {reason}: {count}" for reason, count in summary["reasons"]]
    return "\n".join(lines)


def read_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Find all businesses of one kind in a city", epilog="Kinds: " + ", ".join(KINDS)
    )
    parser.add_argument(
        "city",
        nargs="?",
        default="",
        help='for example Berlin, "Bristol, UK" or "Leeds, UK; York, UK"',
    )
    parser.add_argument(
        "--list",
        metavar="FILE",
        help="check the businesses in your own CSV or Excel file, instead of a city and a kind",
    )
    parser.add_argument("kind", nargs="?", default="", help='for example dentist or "car repair"')
    parser.add_argument(
        "--tag",
        action="append",
        metavar="KEY=VALUE",
        help="any other kind from the map, for example shop=pet (see wiki.openstreetmap.org)",
    )
    parser.add_argument(
        "--overture",
        action="store_true",
        help="add the businesses that only Overture Maps has: many of them are closed",
    )
    parser.add_argument(
        "--no-websites", action="store_true", help="only use the map, visit no websites"
    )
    parser.add_argument(
        "--with-email", action="store_true", help="only businesses that have an email"
    )
    parser.add_argument(
        "--limit", type=int, help="only the first LIMIT businesses, for a quick try"
    )
    parser.add_argument(
        "--json", action="store_true", help="also save a JSON file, for other programs"
    )
    args = parser.parse_args()
    args.kind = " ".join(args.kind.lower().replace("_", " ").split())
    if args.list:
        if args.city or args.tag or args.overture or args.no_websites:
            parser.error("--list needs no city, kind, --tag, --overture or --no-websites")
        return args
    if not split_cities(args.city):
        parser.error("choose a city, or your own list with --list")
    if not args.tag and args.kind not in KINDS:
        parser.error(f"choose a kind: {', '.join(KINDS)}\nor use --tag, for example --tag shop=pet")
    if args.overture and args.tag:
        parser.error("--overture only works with a kind from the list, not with --tag")
    args.tags = args.tag or KINDS[args.kind]
    args.kind = args.kind or args.tags[0].split("=")[-1].replace("_", " ")
    return args


def choose_city(db: sqlite3.Connection, name: str, say: Callable[[str], object] = print) -> City:
    """Return the city. Raise SearchError if there is none or if it is not clear which one is meant."""
    cities = remember(db, f"city {name.casefold()}", lambda: find_cities(name), days=30)
    if not cities:
        raise SearchError(f"Cannot find a city called {name}")
    others = "".join(f"\n  {city['full_name']}" for city in cities[1:6])
    if not is_clear(cities, name):
        raise SearchError(
            f"Which one? Add the region or country, or copy a line:\n  {cities[0]['full_name']}{others}",
            [city["full_name"] for city in cities[:6]],
        )
    city = cities[0]
    say(f"City: {city['full_name']}")
    if others:
        say(f"Not these places with the same name:{others}")
    if city["inside"].startswith("around"):
        say("The map has no border for this city, so the search covers 10 km around its center")
    return city


def search_map(
    db: sqlite3.Connection, city: City, tags: list[str], say: Callable[[str], object] = print
) -> tuple[list[Place], list[Place]]:
    """Return the businesses in OpenStreetMap without repeats, and the former ones."""
    found = remember(
        db,
        f"places 2 {city['inside']} {' '.join(tags)}",
        lambda: find_places(city["inside"], tags),
        days=7,
    )
    places: list[Place] = []
    former: list[Place] = []
    unnamed = 0
    for element in found:
        try:
            (former if is_former(element, tags) else places).append(
                parse_place(element, city["name"], city["country"])
            )
        except (KeyError, TypeError, ValueError):
            unnamed += 1  # one incomplete place must not stop the others
    unique = drop_repeats(places)
    say(
        f"On the map: {len(found) - len(former)}. Skipped: {unnamed} without a name, "
        f"{len(places) - len(unique)} repeated"
    )
    return unique, former


def add_overture(
    db: sqlite3.Connection,
    city: City,
    kind: str,
    places: list[Place],
    former: Iterable[Place] = (),
    say: Callable[[str], object] = print,
) -> tuple[list[Place], list[Place]]:
    """Fill the empty cells of the places from Overture Maps.

    Return them, and the businesses that only Overture has. If Overture has a problem, go on without
    it.
    """
    say("Reading Overture Maps, this takes a minute or two the first time")
    try:
        # With other details in overture.py, change the number: then old answers are not used any
        # more
        more = remember(
            db,
            f"overture 5 {city['inside']} {kind}",
            lambda: overture.find_more(kind, border(city["inside"]), city["name"]),
            days=30,
        )
    except (requests.RequestException, ValueError) as problem:
        say(f"Going on without Overture: {problem}")
        return places, []
    together = drop_repeats(overture.merge(places, more, city["name"]))
    full = {place["id"]: place for place in together}
    result = [full.pop(place["id"], place) for place in places]
    websites, phones = (
        sum(new[field] != old[field] for new, old in zip(result, places, strict=True))
        for field in ("website", "phone")
    )
    say(f"From Overture: {websites} missing websites and {phones} missing phones")
    closed = overture.finder_for(former)
    return result, [
        place
        for place in full.values()
        if not any(overture.match(one, place, city["name"]) >= 2 for one in closed(place))
    ]


def add_register(
    db: sqlite3.Connection,
    city: City,
    kind: str,
    places: list[Place],
    others: list[Place],
    say: Callable[[str], object] = print,
) -> tuple[list[Place], list[Place]]:
    """Look for every business in the official list of its country.

    Return the places, and the others that are in it.
    """
    official = register_of(city)
    if not official or kind not in official.kinds or not places + others:
        return places, []
    say(f"Reading {official.name}")
    # The other lists are read only around these businesses, and the hotels can be farther out than
    # the bakeries
    where = city["country"] if official.one_file else f"{city['inside']} {kind}"
    try:
        register = remember(
            db, f"register 3 {where}", lambda: official.read(places + others, kind, say), days=7
        )
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        ElementTree.ParseError,
    ) as problem:
        say(f"Going on without {official.name}: {problem}")
        return places, []
    if not register:  # an empty answer does not mean that every business is closed
        say(f"Going on without {official.name}: it is empty")
        return places, []
    trust.look_up(places + others, register, city["name"])

    def proved(place):
        return "id" in place["register"] and not place["register"]["closed"]

    known = {place["register"].get("id") for place in places}
    by_number = {place["register"]["id"]: place for place in others if proved(place)}
    new = [place for number, place in by_number.items() if number not in known]
    say(
        f"In {official.name}: {sum(map(proved, places))} of {len(places)}, "
        f"and {len(new)} more that the map does not have"
    )
    return places, new


def add_nearest(
    db: sqlite3.Connection, places: list[Place], country: str, say: Callable[[str], object] = print
) -> None:
    """For a business without an address, remember the nearest one on the map.

    It is only a hint where to look.
    """
    questions = {
        id(place): f"nearest 1 {place['latitude']} {place['longitude']}"
        for place in places
        if not place["address"]
    }
    new = [
        place
        for place in places
        if id(place) in questions and not saved(db, questions[id(place)], days=30)
    ]
    try:
        for start in range(0, len(new), 300):
            batch = new[start : start + 300]
            say("Looking for the nearest addresses")
            for place, address in zip(batch, nearest_addresses(batch, country), strict=True):
                save(db, questions[id(place)], address)
    except (requests.RequestException, ValueError, KeyError) as problem:
        say(f"Going on without the nearest addresses: {problem}")
    for place in places:
        known = id(place) in questions and saved(db, questions[id(place)], days=30)
        place["nearest_address"] = known[0] if known else ""


def find_businesses(
    db: sqlite3.Connection,
    city_name: str,
    kind: str,
    tags: list[str],
    with_overture: bool = False,
    say: Callable[[str], object] = print,
    fill: bool = True,
) -> tuple[City, list[Place]]:
    """Return the city and its businesses of one kind, sorted by name.

    The websites are not checked yet. Overture fills the gaps, if it knows this kind of business.
    Its other businesses are often closed, so they are only added if an official list has them too,
    or if you want them.
    """
    try:
        city = choose_city(db, city_name, say)
        places, former = search_map(db, city, tags, say)
    except requests.RequestException as problem:
        raise SearchError(
            f"OpenStreetMap is busy or not reachable, try again in a few minutes: {problem}"
        ) from problem
    except ValueError as problem:
        raise SearchError(f"The search did not work: {problem}") from problem
    others: list[Place] = []
    proved: list[Place] = []
    if fill or with_overture:
        places, others = add_overture(db, city, kind, places, former, say)
        places, proved = add_register(db, city, kind, places, others, say)
    if with_overture:
        places += others
        say(f"Only in Overture: {len(others)}")
    else:
        places += proved
    if not places:
        raise SearchError(f"There is no {kind} in {city['full_name']} on the map")
    mark_chains(places)
    add_nearest(db, places, city["country"], say)
    for place in places:
        place["kind"], place["country"] = kind, city["country"]
    return city, sorted(places, key=lambda place: simplify(place["name"]))


def find_in_cities(
    db: sqlite3.Connection, names: list[str], *search: Any, **options: Any
) -> tuple[list[City], list[Place]]:
    """Search one or several cities. One that is not found does not stop the others."""
    cities, places = [], {}
    for name in names:
        try:
            city, found = find_businesses(db, name, *search, **options)
        except SearchError as problem:
            if len(names) == 1:
                raise
            print(problem)
            continue
        cities.append(city)
        places.update({place["id"]: place for place in found})  # two borders can overlap
    if not cities:
        raise SearchError("None of these cities worked")
    return cities, list(places.values())


def together(cities: list[City]) -> dict[str, str]:
    """Leeds, York and Hull, United Kingdom"""
    *first, last = [city["name"] for city in cities]
    countries = dict.fromkeys(city["country_name"] for city in cities)
    return {
        "name": f"{', '.join(first)} and {last}" if first else last,
        "country_name": ", ".join(countries),
    }


def file_name(cities: list[City]) -> str:
    names = [simplify(city["name"]) for city in cities]
    return "-".join(names) if len(names) < 4 else f"{names[0]}-and-{len(names) - 1}-more"


def save_files(
    places: list[Place], summary: dict[str, Any], name: str, with_json: bool = False
) -> None:
    folder = Path("results")
    folder.mkdir(exist_ok=True)
    path = folder / name.replace(" ", "-")
    try:
        save_excel(places, summary, f"{path}.xlsx")
        save_csv(places, f"{path}.csv")
        save_html(places, summary, f"{path}.html")
        if with_json:
            save_json(places, summary, f"{path}.json")
    except PermissionError as error:
        sys.exit(f"Cannot write {error.filename}. Close it in Excel and run again.")
    endings = ".xlsx, .csv, .html and .json" if with_json else ".xlsx, .csv and .html"
    print(f"Saved {len(places)} businesses to {path}{endings}")


def main() -> None:
    start = time.monotonic()
    args = read_arguments()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(
            errors="replace"
        )  # a rare letter must not stop the program on Windows

    with closing(open_db("finder.db")) as db:
        forget_old(db)
        try:
            if args.list:
                file = Path(args.list)
                places = read_list(file.name, file.read_bytes())
                title, name = list_title(file.name), simplify(file.stem) or "list"
                mark_chains(places)
            else:
                cities, places = find_in_cities(
                    db,
                    split_cities(args.city),
                    args.kind,
                    args.tags,
                    args.overture,
                    fill=not args.tag and not args.no_websites,
                )
                title = title_of(args.kind, together(cities))
                name = f"{file_name(cities)}-{args.kind}"
        except (SearchError, ValueError) as problem:
            sys.exit(str(problem))
        except OSError:
            sys.exit(f"Cannot read {args.list}")
        places = places[: args.limit]
        try:
            if not args.no_websites:
                print("Looking for websites that are not on the map")
                find_websites(db, places)
                print("Checking the websites")
            check_websites(db, places, not args.no_websites)
        except KeyboardInterrupt:
            print("Stopped. Saving what is ready, run the same command to continue.")
            check_websites(db, places, visit_websites=False)

    if args.with_email:
        places = [business for business in places if business["email"]]
        if not places:
            sys.exit("None of these businesses has an email")
    places.sort(key=by_group)
    summary = summarize(title, places)
    save_files(
        places,
        summary,
        # a part of the list never replaces the file with all of it
        name + "-with-email" * args.with_email + (f"-first-{args.limit}" if args.limit else ""),
        args.json,
    )
    print(report(summary))
    print(f"This took {in_words(time.monotonic() - start)}")


if __name__ == "__main__":
    main()
