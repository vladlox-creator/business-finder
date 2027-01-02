"""Run one search at a time in the background, so the app can show the progress."""

import logging
import sqlite3
import threading
import time
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

from business_finder.appdata import open_app_db, own_websites, save_search, save_time
from business_finder.check import TAKEN
from business_finder.emails import website_of
from business_finder.finder import (
    SearchError,
    check_websites,
    find_businesses,
    find_websites,
    mark_chains,
)
from business_finder.ownlist import list_title
from business_finder.places import KINDS, split_cities, title_of
from business_finder.rows import Place
from business_finder.storage import forget_check, forget_old, known_check, open_db
from business_finder.timing import about, estimate, in_words, seconds_left
from business_finder.web import robots, silent

SAVE_EVERY = 10  # websites


class Stopped(Exception):
    """Somebody pressed Stop."""


def what_is_unclear(problem: SearchError) -> str:
    if problem.cities:
        return "There are several places with this name. Which one?"
    return str(problem)


class Background:
    def __init__(self, folder: Path | str) -> None:
        self.folder = Path(folder)
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None
        self.place_in_line = ""  # Leeds (2 of 3), if there are several cities
        self.started = self.ends = 0.0  # ends is 0 as long as nobody can say it
        self.state = {
            "running": False,
            "message": "",
            "done": 0,
            "total": 0,
            "search": None,
            "error": "",
            "cities": [],
            "city": "",
            "kind": "",
        }

    def show(self, **changes: Any) -> None:
        if changes.get("message") and self.place_in_line:
            changes["message"] = f"{self.place_in_line}: {changes['message']}"
        with self.lock:
            self.state.update(changes)

    def now(self) -> dict[str, Any]:
        with self.lock:
            return {**self.state, "time": self.describe_time() if self.state["running"] else ""}

    def describe_time(self) -> str:
        """About 4 min left, 1 min 10 s so far"""
        now = time.monotonic()
        so_far = f"{in_words(now - self.started)} so far"
        if not self.ends:
            return so_far
        left = about(max(0, self.ends - now))
        return f"{left}{' for this city' if self.place_in_line else ''}, {so_far}"

    def start(
        self, city: str, kind: str, again: bool = False, places: list[Place] | None = None
    ) -> bool:
        """Start a search. Return False if another one is still running.

        The free map services allow only one at a time. With again, every website is opened again,
        also if its last check is new. Several cities with ";" between them are searched one after
        the other, and every one gets its own list. Places are the businesses from your own list, and then the
        city is the name of the file.
        """
        with self.lock:
            if self.state["running"]:
                return False
            self.state = {
                "running": True,
                "message": f"Reading {city}" if places else f"Looking for {city} on the map",
                "done": 0,
                "total": 0,
                "search": None,
                "error": "",
                "cities": [],
                "city": city,
                "kind": kind,
            }
        self.started, self.ends = time.monotonic(), 0.0
        self.stopping.clear()
        silent.clear()
        robots.cache_clear()  # the app can run for weeks, and websites change their rules
        self.thread = threading.Thread(
            target=self.run, args=(city, kind, again, places), daemon=True
        )
        self.thread.start()
        return True

    def stop(self) -> None:
        self.stopping.set()
        if self.now()["running"]:
            self.show(message="Stopping")

    def check_one(self, place: Place, website: str) -> Place:
        """Check a website that you found yourself. Return the business with its new details."""
        place = {**place, "website": website, "unsure_website": False}
        for field in "phone", "address":  # these came from the old website, not from the map
            if place[f"{field}_status"] == TAKEN:  # type: ignore[literal-required]
                place[field] = ""  # type: ignore[literal-required]
        if place.pop("hours_from_website", False):
            place["opening_hours"] = ""
        with closing(open_db(self.folder / "finder.db")) as db:
            forget_check(db, place)
            check_websites(db, [place], progress=lambda *numbers: None)
        return place

    def run(self, city: str, kind: str, again: bool, places: list[Place] | None) -> None:
        try:
            with (
                closing(open_db(self.folder / "finder.db")) as db,
                closing(open_app_db(self.folder / "app.db")) as app_db,
            ):
                forget_old(db)
                cities = [city] if places else split_cities(city)
                if len(cities) > 1:
                    self.search_cities(db, app_db, cities, kind, again)
                else:
                    self.search(db, app_db, cities[0], kind, again, places)
        except SearchError as problem:
            self.show(error=what_is_unclear(problem), cities=list(problem.cities))
        except Stopped:
            self.show(message="Stopped")
        except Exception:
            logging.exception("The search failed")
            self.show(
                error="Something went wrong. More is in log.txt in your folder Business Finder, or in the "
                "window where you started the app."
            )
        finally:
            self.place_in_line = ""
            self.show(running=False)

    def search_cities(
        self,
        db: sqlite3.Connection,
        app_db: sqlite3.Connection,
        cities: list[str],
        kind: str,
        again: bool,
    ) -> None:
        """One city that is not found does not stop the others."""
        problems = []
        for number, city in enumerate(cities, start=1):
            self.place_in_line = f"{city} ({number} of {len(cities)})"
            self.ends = 0.0
            self.show(done=0, total=0, search=None)
            try:
                self.search(db, app_db, city, kind, again, None)
            except SearchError as problem:
                problems.append(f"{city}: {what_is_unclear(problem)}")
            if self.stopping.is_set():
                return
        self.place_in_line = ""
        took = in_words(time.monotonic() - self.started)
        self.show(message=f"Ready in {took}", error=". ".join(problems))

    def search(
        self,
        db: sqlite3.Connection,
        app_db: sqlite3.Connection,
        city_name: str,
        kind: str,
        again: bool,
        own_list: list[Place] | None,
    ) -> None:
        began = time.monotonic()

        def check_stop():
            if self.stopping.is_set():
                raise Stopped

        def say(text):
            check_stop()
            self.show(message=text)

        if own_list:
            city: Mapping[str, Any] = {"full_name": city_name}
            places, title = own_list, list_title(city_name)
            mark_chains(places)
        else:
            city, places = find_businesses(db, city_name, kind, KINDS[kind], say=say)
            title = title_of(kind, city)
        own = own_websites(app_db)
        for place in places:
            if place["id"] in own:
                place["map_website"], place["website"] = place["website"], own[place["id"]]
                place["unsure_website"] = False
        if again:
            for place in places:
                for website in place["website"], website_of(place["map_email"]):
                    forget_check(db, {**place, "website": website})

        def save_ready():
            """Save what is known now.

            Use copies, because the check needs the details as they are on the map.
            """
            ready = [place.copy() for place in places]
            check_websites(db, ready, visit_websites=False)
            return save_search(app_db, city, kind, ready, finished=False, title=title)

        def progress(message, after=0.0):
            """After is how long the next step takes."""
            start = time.monotonic()

            def step(number, total):
                check_stop()
                now = time.monotonic()
                self.ends = now + seconds_left(number, total, now - start) + after
                self.show(message=message, done=number, total=total)
                if number and number % SAVE_EVERY == 0:
                    save_ready()

            return step

        self.show(search=save_ready())
        to_check = {
            place["website"] for place in places if place["website"] and not known_check(db, place)
        }
        try:
            find_websites(
                db,
                places,
                progress("Looking for websites that are not on the map", estimate(len(to_check))),
                again,
                check_stop,
            )
            check_websites(db, places, progress=progress("Checking websites"), waiting=check_stop)
        except Stopped:
            save_ready()
            action = "Choose the list again" if own_list else "Search again"
            self.show(message=f"Stopped. {action} to go on")
            return
        took = time.monotonic() - began
        number = save_search(app_db, city, kind, places, finished=True, title=title)
        save_time(app_db, number, took)
        self.show(message=f"Ready in {in_words(took)}")
