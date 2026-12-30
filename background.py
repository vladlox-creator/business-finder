"""Run one search at a time in the background, so the app can show the progress."""
import logging
import threading
from contextlib import closing
from pathlib import Path

from appdata import open_app_db, save_search
from finder import SearchError, check_websites, find_businesses
from places import KINDS
from storage import open_db
from web import robots

SAVE_EVERY = 10  # websites


class Stopped(Exception):
    """Somebody pressed Stop."""


class Background:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.thread = None
        self.state = {"running": False, "message": "", "done": 0, "total": 0, "search": None, "error": "", "cities": [],
                      "kind": ""}

    def show(self, **changes):
        with self.lock:
            self.state.update(changes)

    def now(self):
        with self.lock:
            return dict(self.state)

    def start(self, city, kind, with_overture=False):
        """Start a search. Return False if another one is still running: the free map services allow no more."""
        with self.lock:
            if self.state["running"]:
                return False
            self.state = {"running": True, "message": f"Looking for {city} on the map", "done": 0, "total": 0,
                          "search": None, "error": "", "cities": [], "kind": kind}
        self.stopping.clear()
        robots.cache_clear()  # the app can run for weeks, and websites change their rules
        self.thread = threading.Thread(target=self.run, args=(city, kind, with_overture), daemon=True)
        self.thread.start()
        return True

    def stop(self):
        self.stopping.set()

    def run(self, city, kind, with_overture):
        try:
            with (closing(open_db(self.folder / "finder.db")) as db,
                  closing(open_app_db(self.folder / "app.db")) as app_db):
                self.search(db, app_db, city, kind, with_overture)
        except SearchError as problem:
            text = "There are several places with this name. Which one?" if problem.cities else str(problem)
            self.show(error=text, cities=list(problem.cities))
        except Exception:
            logging.exception("The search failed")
            self.show(error="Something went wrong. The window where you started the app says more.")
        finally:
            self.show(running=False)

    def search(self, db, app_db, city_name, kind, with_overture):
        city, places = find_businesses(db, city_name, kind, KINDS[kind], with_overture,
                                       say=lambda text: self.show(message=text))

        def save_ready():
            """Save what is known now. Use copies, because the check needs the details as they are on the map."""
            ready = [dict(place) for place in places]
            check_websites(db, ready, visit_websites=False)
            return save_search(app_db, city, kind, ready, finished=False)

        def progress(number, total):
            self.show(message="Checking websites", done=number, total=total)
            if self.stopping.is_set():
                raise Stopped
            if number and number % SAVE_EVERY == 0:
                save_ready()

        self.show(search=save_ready())
        try:
            check_websites(db, places, progress=progress)
        except Stopped:
            save_ready()
            self.show(message="Stopped. Search again to go on")
            return
        save_search(app_db, city, kind, places, finished=True)
        self.show(message="Ready")
