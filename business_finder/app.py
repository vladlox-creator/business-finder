"""The app: search, look at the results and keep your own list, in the browser.

Run: python app.py

It has no login. On a web server, put it behind one that asks for a password, and set APP_HOST to
the name of the website and APP_FOLDER to the folder where the app lives, for example /finder.
"""

import io
import os
from collections.abc import Callable, Mapping
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import waitress
from flask import (
    Flask,
    Response,
    abort,
    current_app,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from werkzeug.exceptions import HTTPException, NotFound
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from business_finder.appdata import (
    PROJECT_STATUSES,
    STATUSES,
    add_project,
    all_projects,
    all_searches,
    change_project,
    delete_search,
    get_place,
    get_search,
    group_of,
    list_finder,
    my_list,
    open_app_db,
    places_of,
    save_chain,
    save_to_list,
    save_website,
)
from business_finder.background import Background
from business_finder.check import CONFIRMED, DIFFERENT, MAP_ONLY, simplify
from business_finder.export import save_excel
from business_finder.finder import summarize
from business_finder.jobs import find_jobs, jobs_file
from business_finder.links import call_links, form_link, google_maps_link, search_link, write_link
from business_finder.places import KINDS, clean_website
from business_finder.rows import Place
from business_finder.score import LEADS, LOOK_FIRST, OPENED, SENTENCES, explain, lead, order
from business_finder.trust import trust

# What the list shows of every business
SHOWN = (
    "id",
    "name",
    "address",
    "postcode",
    "phone",
    "email",
    "latitude",
    "longitude",
    "website_check",
)
PLAIN_LETTERS = str.maketrans(
    {"ł": "l", "ø": "o", "đ": "d", "æ": "ae", "œ": "oe", "ı": "i"}
)  # for file names
ERRORS = {
    400: "The app does not understand this. Go back and check what you typed.",
    403: "The app only answers its own pages. Open it again from the start.",
    409: "A search is still running. Stop it or wait, then try again.",
    404: "This page does not exist. The business or the search is not saved here any more.",
}

# The page may load only its own files and the map
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; font-src 'self'; "
    "form-action 'self'; img-src 'self' data: https://tile.openstreetmap.org; base-uri 'none'; "
    "frame-ancestors 'none'"
)


def fits(place: Place) -> bool:
    """A website that shows the phone, address or email of the business.

    If we don't know them, nobody can say.
    """
    row: dict[str, Any] = dict(place)
    details = [row[f"{field}_status"] for field in ("phone", "address", "email") if row[field]]
    return not place["read"] or CONFIRMED in details or not {DIFFERENT, MAP_ONLY} & set(details)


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


def is_refused(mine: Mapping[str, Any] | None) -> bool:
    return mine is not None and mine["status"] == "do not contact"


def create_app(
    folder: Path | str = ".", demo: bool = False, today: Callable[[], date] = date.today
) -> Flask:
    """Make the app.

    The folder is where finder.db and app.db are. In the demo you can look, but not search or save.
    """
    app = Flask(__name__)
    app.jinja_env.globals.update(demo=demo, statuses=STATUSES)
    app.jinja_env.filters.update(
        day=lambda text: day(text, today()),
        when=lambda text: when(text, today()),
        calls=call_links,
        write=write_link,
        form=form_link,
        look=search_link,
        google_maps=google_maps_link,
        trust=trust,
    )
    app.before_request(protect)

    @app.context_processor
    def menu():  # without Job Scraper and without projects, the page Work has nothing to show
        return {"has_work": jobs_file().is_file() or bool(all_projects(db()))}

    app.after_request(add_headers)
    background = Background(folder)
    app.extensions["background"] = background

    def db():
        if "db" not in g:
            g.db = open_app_db(Path(folder) / "app.db")
        return g.db

    @app.teardown_appcontext
    def close(_):
        if "db" in g:
            g.db.close()

    @app.errorhandler(HTTPException)
    def error_page(error):
        return render_template(
            "error.html", text=ERRORS.get(error.code, "Something went wrong.")
        ), error.code

    @app.get("/")
    def start_page():
        searches = all_searches(db())
        find = list_finder(my_list(db()))
        ready = {
            search["id"]: sum(
                lead(place) == "ready" and not is_refused(find(place))
                for place in places_of(db(), search)
            )
            for search in searches
        }
        return render_template(
            "find.html",
            kinds=KINDS,
            searches=searches,
            ready=ready,
            state=background.now(),
            typed=request.args,
        )

    def find_search(number):
        return get_search(db(), number) or abort(404)

    def row_links(place):
        """Return the text and the address of the useful links for a business in the list."""
        if place.get("namesake"):
            links = [("Open it", place["namesake"])]
        else:
            links = (
                [("Open the website", place["website"])] if place["website_check"] != "gone" else []
            )
            if place["website_check"] in LOOK_FIRST and not demo:
                links.append(("Search the web", search_link(place)))
        if lead(place) == "not sure" and not demo:
            links.append(("Look on Google Maps", google_maps_link(place)))
        return [
            (text, link) for text, link in links if link.lower().startswith(("http://", "https://"))
        ]

    @app.get("/search/<int:number>")
    def results_page(number):
        search = find_search(number)
        find = list_finder(my_list(db()))
        places = []
        found = places_of(db(), search)
        for place in sorted(found, key=order):
            tone, reason, detail = explain(place)
            mine = find(place)
            phone, call = next(iter(call_links(place["phone"])), ("", ""))
            places.append(
                {
                    **{key: value for key, value in place.items() if key in SHOWN},
                    "phone": phone,
                    "call": call,
                    "write": write_link(place["email"]),
                    "form": form_link(place),
                    "nearest_address": place.get("nearest_address", ""),
                    "links": row_links(place),
                    "open": trust(place),
                    "tone": tone,
                    "reason": reason,
                    "detail": detail,
                    "group": "skipped" if is_refused(mine) else lead(place),
                    "status": mine["status"] if mine else "",
                }
            )
        places.sort(key=lambda place: (LEADS.index(place["group"]), is_refused(place)))
        return render_template(
            "results.html", search=search, places=places, running=is_running(number)
        )

    def is_running(number):
        state = background.now()
        return state["running"] and state["search"] == number

    @app.post("/search/<int:number>/delete")
    def remove_search(number):
        find_search(number)
        if is_running(number):
            abort(409)
        delete_search(db(), number)
        if background.now()["search"] == number:
            background.show(search=None, message="")
        return redirect(url_for("start_page"))

    @app.post("/search/<int:number>/excel")
    def excel(number):
        """Save the rows that the page shows, in the same order."""
        search, file = find_search(number), io.BytesIO()
        saved = {place["id"]: place for place in places_of(db(), search)}
        places = [saved[name] for name in request.form.get("ids", "").split() if name in saved]
        if not places:
            abort(400)
        save_excel(places, summarize(search["title"], places), file)
        file.seek(0)
        name = simplify(search["title"]).replace(" ", "-").translate(PLAIN_LETTERS)
        return send_file(file, as_attachment=True, download_name=f"{name}.xlsx")

    def find_business(place_id):
        """Return a business and its row on your list, if it is there."""
        place = get_place(db(), place_id)
        mine = list_finder(my_list(db()))(
            place or {"id": place_id, "name": "", "phone": "", "website": ""}
        )
        return place or mine or abort(404), mine

    @app.get("/business/<path:place_id>")
    def business_page(place_id):
        place, mine = find_business(place_id)
        problems = [
            (problem, SENTENCES[problem])
            for problem in place["website_problems"].split("; ")
            if problem
        ]
        return render_template(
            "business.html",
            place=place,
            mine=mine,
            problems=problems,
            reason=explain(place),
            saved="saved" in request.args,
            unsure="unsure" in request.args,
            look_first=place["website_check"] in LOOK_FIRST,
            facts=problems or place["website_check"] in OPENED,
        )

    @app.post("/business/<path:place_id>")
    def save_business(place_id):
        place, mine = find_business(place_id)
        # The lists send only one detail. Then the others stay as they are
        old = mine or {"status": "", "next_contact": "", "note_of_mine": ""}
        status = request.form.get("status", old["status"])
        next_contact = request.form.get("next_contact", old["next_contact"])
        note = request.form.get("note", old["note_of_mine"]).strip()[:5000]
        if not mine and (note or next_contact):
            status = status or "new"  # a note without a status must not get lost
        chosen = "next_contact" in request.form or next_contact > today().isoformat()
        if status == "contacted" != old["status"] and not chosen:
            next_contact = (today() + timedelta(days=7)).isoformat()  # so nobody is forgotten
        try:
            if next_contact:
                date.fromisoformat(next_contact)
            # A business from another source keeps its old row on the list, so there are never two
            save_to_list(
                db(),
                {**place, "id": mine["id"] if mine else place["id"]},
                status,
                note,
                next_contact,
            )
        except ValueError:
            abort(400)
        return redirect(url_for("business_page", place_id=place_id, saved=1))

    @app.post("/business/<path:place_id>/chain")
    def change_chain(place_id):
        place, _ = find_business(place_id)
        save_chain(db(), place, "chain" in request.form)
        return redirect(url_for("business_page", place_id=place_id))

    @app.post("/business/<path:place_id>/website")
    def change_website(place_id):
        """Check the website that you found yourself, or go back to the one from the map."""
        place, mine = find_business(place_id)
        back = "map" in request.form
        typed = request.form.get("website", "").strip()[:2000]
        website = place.get("map_website", "") if back else clean_website(typed)
        if (back and "map_website" not in place) or not (back or website):
            abort(400)
        if background.now()["running"]:  # at its end, the search would write the old details again
            abort(409)
        from_map = place.get("map_website", place["website"])
        place = background.check_one(place, website)
        if back:
            del place["map_website"]
        else:
            place["map_website"] = from_map
        save_website(db(), place)
        if mine:
            save_to_list(
                db(),
                {**place, "id": mine["id"]},
                mine["status"],
                mine["note_of_mine"],
                mine["next_contact"],
            )
        return redirect(
            url_for("business_page", place_id=place_id, unsure=None if back or fits(place) else 1)
        )

    @app.get("/my-list")
    def list_page():
        rows = my_list(db())
        groups = {
            name: [row for row in rows if group_of(row, today()) == name]
            for name in ("to do", "waiting", "won", "closed")
        }
        return render_template(
            "my_list.html",
            groups=groups,
            total=len(rows),
            today=today().isoformat(),
            tomorrow=(today() + timedelta(days=1)).isoformat(),
        )

    @app.get("/work")
    def work_page():
        words, remote = request.args.get("words", "")[:200], "remote" in request.args
        projects = all_projects(db())
        return render_template(
            "work.html",
            projects=projects,
            project_statuses=PROJECT_STATUSES,
            today=today().isoformat(),
            words=words,
            remote=remote,
            found=None if demo else find_jobs(words, remote),
            saved={project["link"] for project in projects},
        )

    @app.post("/work")
    def new_project():
        title, link, price = (
            " ".join(request.form.get(name, "").split())[:500]
            for name in ("title", "link", "price")
        )
        try:
            number = add_project(db(), title, link, price)
        except ValueError:
            abort(400)
        return redirect(url_for("work_page", _anchor=f"project-{number}"))

    @app.post("/work/<int:number>")
    def save_project(number):
        next_step = request.form.get("next_step", "")
        try:
            if next_step:
                date.fromisoformat(next_step)
            change_project(
                db(),
                number,
                request.form.get("status", ""),
                request.form.get("note", "").strip()[:5000],
                next_step,
            )
        except ValueError:
            abort(400)
        return redirect(url_for("work_page", _anchor=f"project-{number}"))

    @app.post("/search")
    def start_search():
        city, kind = " ".join(request.form.get("city", "").split())[:200], request.form.get("kind")
        if not city or kind not in KINDS:
            abort(400)
        if not background.start(city, kind, "again" in request.form):
            return redirect(
                url_for("start_page", city=city, kind=kind)
            )  # the page says why, and keeps what you typed
        return redirect(url_for("start_page"))

    @app.post("/stop")
    def stop_search():
        background.stop()
        return redirect(url_for("start_page"))

    @app.get("/progress")
    def progress():
        return jsonify(background.now())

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
