"""The app: search, look at the results and keep your own list, in the browser.

Run: python app.py

It has no login. On a web server, put it behind one that asks for a password, and set APP_HOST to
the name of the website and APP_FOLDER to the folder where the app lives, for example /finder.
"""

import os
from collections.abc import Callable
from contextlib import closing
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import waitress
from flask import (
    Flask,
    Response,
    abort,
    current_app,
    g,
    render_template,
    request,
)
from werkzeug.exceptions import HTTPException, NotFound
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from business_finder.appdata import (
    STATUSES,
    all_projects,
    open_app_db,
)
from business_finder.background import Background
from business_finder.jobs import jobs_file
from business_finder.links import call_links, form_link, google_maps_link, search_link, write_link
from business_finder.pages import business_pages, db, list_pages, search_pages, work_pages
from business_finder.timing import in_words
from business_finder.trust import trust

ERRORS = {
    400: "The app does not understand this. Go back and check what you typed.",
    403: "The app only answers its own pages. Open it again from the start.",
    409: "A search is still running. Stop it or wait, then try again.",
    413: "This file is too big. The app reads files up to 5 MB.",
    404: "This page does not exist. The business or the search is not saved here any more.",
}

# The page may load only its own files and the map
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; font-src 'self'; "
    "form-action 'self'; img-src 'self' data: https://tile.openstreetmap.org; base-uri 'none'; "
    "frame-ancestors 'none'"
)


def protect() -> None:
    """Other websites that are open in your browser must not use the app.

    They can send forms to 127.0.0.1, so a form must come from our own page. And they can give their
    own name the address 127.0.0.1, so only the names that we know are answered.
    """
    known = {"127.0.0.1", "localhost", *os.environ.get("APP_HOST", "").split()}
    if urlsplit(f"//{request.host}").hostname not in known:
        abort(403)
    if (
        request.method == "POST"
        and urlsplit(request.headers.get("Origin", "")).netloc != request.host
    ):
        abort(403)
    if request.method == "POST" and current_app.jinja_env.globals["demo"]:
        abort(403)


def add_headers(response: Response) -> Response:
    response.headers["Content-Security-Policy"] = POLICY
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = (
        "strict-origin-when-cross-origin"  # the map wants to know who asks
    )
    if response.mimetype == "text/html":
        response.headers["Cache-Control"] = (
            "no-store"  # when you go back, the list shows the new status
        )
    return response


def day(text: str, today: date) -> str:
    """2027-01-08 becomes 8 January, with the year if it is another one."""
    then = date.fromisoformat(text[:10])
    return f"{then.day} {then:%B}" + (f" {then.year}" if then.year != today.year else "")


def when(text: str, today: date) -> str:
    """Say how far away a planned day is."""
    days = (date.fromisoformat(text) - today).days
    if days < 0:
        return f"{-days} day{'s' if days < -1 else ''} late"
    return ("Today", "Tomorrow")[days] if days < 2 else day(text, today)


def menu() -> dict[str, bool]:
    """Without Job Scraper and without projects, the page Work has nothing to show."""
    return {"has_work": jobs_file().is_file() or bool(all_projects(db()))}


def close_db(_: BaseException | None) -> None:
    if "db" in g:
        g.db.close()


def error_page(error: HTTPException) -> tuple[str, int]:
    text = ERRORS.get(error.code or 500, "Something went wrong.")
    return render_template("error.html", text=text), error.code or 500


def create_app(
    folder: Path | str = ".", demo: bool = False, today: Callable[[], date] = date.today
) -> Flask:
    """Make the app.

    The folder is where finder.db and app.db are. In the demo you can look, but not search or save.
    """
    app = Flask(__name__)
    app.config.update(FOLDER=folder, DEMO=demo, TODAY=today, MAX_CONTENT_LENGTH=5_000_000)
    app.extensions["background"] = Background(folder)
    for group in search_pages, business_pages, list_pages, work_pages:
        app.register_blueprint(group)

    app.jinja_env.globals.update(demo=demo, statuses=STATUSES)
    app.jinja_env.filters.update(
        day=lambda text: day(text, today()),
        when=lambda text: when(text, today()),
        duration=in_words,
        calls=call_links,
        write=write_link,
        form=form_link,
        look=search_link,
        google_maps=google_maps_link,
        trust=trust,
    )
    app.before_request(protect)
    app.after_request(add_headers)
    app.context_processor(menu)
    app.teardown_appcontext(close_db)
    app.register_error_handler(HTTPException, error_page)
    return app


def in_folder(app: Flask, name: str) -> Flask | DispatcherMiddleware:
    """Let the app live at example.com/name. Every other address does not exist."""
    name = name.strip("/")
    return DispatcherMiddleware(NotFound(), {f"/{name}": app}) if name else app


def main() -> None:
    with closing(open_app_db("app.db")):
        pass  # a clear error now is better than one in the browser
    port = int(os.environ.get("PORT") or 5000)
    name = os.environ.get("APP_FOLDER", "")
    print(
        f"Open http://127.0.0.1:{port}{name} in your browser. Press Ctrl+C here to close the app."
    )
    waitress.serve(in_folder(create_app(), name), host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
