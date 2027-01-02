"""The pages of the app. Each group of pages is a blueprint, and app.py puts them together."""

import io
import json
import sqlite3
from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from flask import (
    Blueprint,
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
from werkzeug.wrappers import Response as BaseResponse

from business_finder.appdata import (
    PROJECT_STATUSES,
    add_project,
    all_projects,
    all_searches,
    change_project,
    changes_of,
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
from business_finder.changes import GROUPS
from business_finder.check import CONFIRMED, DIFFERENT, LIST_ONLY, MAP_ONLY, simplify
from business_finder.export import save_excel
from business_finder.finder import summarize
from business_finder.grade import average, built_with, grade
from business_finder.jobs import find_jobs
from business_finder.links import call_links, form_link, google_maps_link, search_link, write_link
from business_finder.ownlist import KIND, MOST_ROWS, read_list
from business_finder.places import KINDS, clean_website, split_cities
from business_finder.rows import Place
from business_finder.score import LEADS, LOOK_FIRST, OPENED, SENTENCES, explain, lead, order
from business_finder.trust import trust

search_pages = Blueprint("search", __name__)
business_pages = Blueprint("business", __name__)
list_pages = Blueprint("my_list", __name__)
work_pages = Blueprint("work", __name__)

MOST_CITIES = 20  # for one search. The map services are free, and for moderate use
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
# For file names
PLAIN_LETTERS = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "æ": "ae", "œ": "oe", "ı": "i"})


def db() -> sqlite3.Connection:
    """Every request opens the file once, and app.py closes it at the end."""
    if "db" not in g:
        g.db = open_app_db(Path(current_app.config["FOLDER"]) / "app.db")
    return g.db


def background() -> Background:
    return current_app.extensions["background"]


def is_demo() -> bool:
    return current_app.config["DEMO"]


def today() -> date:
    """The demo has a day of its own, so its pages always look the same."""
    return current_app.config["TODAY"]()


def fits(place: Place) -> bool:
    """A website that shows the phone, address or email of the business.

    If we don't know them, nobody can say.
    """
    row: dict[str, Any] = dict(place)
    details = [row[f"{field}_status"] for field in ("phone", "address", "email") if row[field]]
    return (
        not place["read"]
        or CONFIRMED in details
        or not {DIFFERENT, MAP_ONLY, LIST_ONLY} & set(details)
    )


def is_refused(mine: Mapping[str, Any] | None) -> bool:
    return mine is not None and mine["status"] == "do not contact"


@search_pages.get("/")
def start(problem: str = "") -> str:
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
        state=background().now(),
        typed=request.args,
        problem=problem,
        most_rows=MOST_ROWS,
        most_cities=MOST_CITIES,
    )


def find_search(number: int) -> sqlite3.Row:
    return get_search(db(), number) or abort(404)


def short_grade(place: Place) -> tuple[str, int] | None:
    mark = grade(place)
    return (mark["letter"], mark["score"]) if mark else None


def built_with_group(place: Place) -> str:
    """What the filter knows: Old WordPress is the most interesting one."""
    return "Old WordPress" if place.get("old_version") else place.get("builder", "")


def row_links(place: Place) -> list[tuple[str, str]]:
    """Return the text and the address of the useful links for a business in the list."""
    if place.get("namesake"):
        links = [("Open it", place["namesake"])]
    else:
        links = [("Open the website", place["website"])] if place["website_check"] != "gone" else []
        if place["website_check"] in LOOK_FIRST and not is_demo():
            links.append(("Search the web", search_link(place)))
    if lead(place) == "no contact":  # the only way to write to some cafes
        links += [
            ("Facebook", place.get("facebook", "")),
            ("Instagram", place.get("instagram", "")),
        ]
    if lead(place) == "not sure" and not is_demo():
        links.append(("Look on Google Maps", google_maps_link(place)))
    return [
        (text, link) for text, link in links if link.lower().startswith(("http://", "https://"))
    ]


@search_pages.get("/search/<int:number>")
def results(number: int) -> str:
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
                "grade": short_grade(place),
                "built": built_with_group(place),
                "tone": tone,
                "reason": reason,
                "detail": detail,
                "group": "skipped" if is_refused(mine) else lead(place),
                "status": mine["status"] if mine else "",
            }
        )
    since, changes = changes_of(db(), number)
    places.sort(key=lambda place: (LEADS.index(place["group"]), is_refused(place)))
    return render_template(
        "results.html",
        search=search,
        places=places,
        running=is_running(number),
        own=search["kind"] == KIND,
        since=since,
        changes=[
            (title, [change for change in changes if change["group"] == group])
            for group, title in GROUPS.items()
        ],
    )


def is_running(number: int) -> bool:
    state = background().now()
    return state["running"] and state["search"] == number


@search_pages.post("/search/<int:number>/delete")
def remove(number: int) -> BaseResponse:
    find_search(number)
    if is_running(number):
        abort(409)
    delete_search(db(), number)
    if background().now()["search"] == number:
        background().show(search=None, message="")
    return redirect(url_for("search.start"))


@search_pages.post("/search/<int:number>/excel")
def excel(number: int) -> Response:
    """Save the rows that the page shows, in the same order."""
    search, file = find_search(number), io.BytesIO()
    saved = {place["id"]: place for place in places_of(db(), search)}
    places = [saved[name] for name in request.form.get("ids", "").split() if name in saved]
    if not places:
        abort(400)
    save_excel(places, summarize(search["title"], places), file, *changes_of(db(), number))
    file.seek(0)
    name = simplify(search["title"]).replace(" ", "-").translate(PLAIN_LETTERS)
    return send_file(file, as_attachment=True, download_name=f"{name}.xlsx")


@search_pages.post("/search")
def run() -> BaseResponse:
    city, kind = " ".join(request.form.get("city", "").split())[:1000], request.form.get("kind")
    if not split_cities(city) or len(split_cities(city)) > MOST_CITIES or kind not in KINDS:
        abort(400)
    if not background().start(city, kind, "again" in request.form):
        return redirect(
            url_for("search.start", city=city, kind=kind)
        )  # the page says why, and keeps what you typed
    return redirect(url_for("search.start"))


@search_pages.post("/list")
def check_list() -> BaseResponse | tuple[str, int]:
    """Check the businesses in a file that you already have."""
    file = request.files.get("file")
    if not file or not file.filename:
        abort(400)
    name = Path(file.filename).name[:100]
    try:
        places = read_list(name, file.read())
    except ValueError as problem:
        return start(str(problem)), 400
    if not background().start(name, KIND, places=places):
        return redirect(url_for("search.start", city=name))
    return redirect(url_for("search.start"))


@search_pages.post("/stop")
def stop() -> BaseResponse:
    background().stop()
    return redirect(url_for("search.start"))


@search_pages.get("/progress")
def progress() -> Response:
    return jsonify(background().now())


def places_near(place: Place) -> list[Place]:
    """Return the newest search that has this business, to compare them."""
    for search in all_searches(db()):
        if place["id"] in json.loads(search["place_ids"]):
            return places_of(db(), search)
    return []


def find_business(place_id: str) -> tuple[Place, Place | None]:
    """Return a business and its row on your list, if it is there."""
    place = get_place(db(), place_id)
    mine = list_finder(my_list(db()))(
        place or {"id": place_id, "name": "", "phone": "", "website": ""}
    )
    return place or mine or abort(404), mine


@business_pages.get("/business/<path:place_id>")
def show_business(place_id: str) -> str:
    place, mine = find_business(place_id)
    problems = [
        (problem, SENTENCES[problem])
        for problem in place["website_problems"].split("; ")
        if problem
    ]
    here = [one for one in places_near(place) if one["id"] != place["id"]]
    return render_template(
        "business.html",
        place=place,
        grade=grade(place),
        others=average(here) if len(here) > 4 else {},
        built_with=built_with(place),
        mine=mine,
        problems=problems,
        reason=explain(place),
        saved="saved" in request.args,
        unsure="unsure" in request.args,
        look_first=place["website_check"] in LOOK_FIRST,
        facts=problems or place["website_check"] in OPENED,
    )


@business_pages.post("/business/<path:place_id>")
def save_business(place_id: str) -> BaseResponse:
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
    return redirect(url_for("business.show_business", place_id=place_id, saved=1))


@business_pages.post("/business/<path:place_id>/chain")
def change_chain(place_id: str) -> BaseResponse:
    place, _ = find_business(place_id)
    save_chain(db(), place, "chain" in request.form)
    return redirect(url_for("business.show_business", place_id=place_id))


@business_pages.post("/business/<path:place_id>/website")
def change_website(place_id: str) -> BaseResponse:
    """Check the website that you found yourself, or go back to the one from the map."""
    place, mine = find_business(place_id)
    back = "map" in request.form
    typed = request.form.get("website", "").strip()[:2000]
    website = place.get("map_website", "") if back else clean_website(typed)
    if (back and "map_website" not in place) or not (back or website):
        abort(400)
    if background().now()["running"]:  # at its end, the search would write the old details again
        abort(409)
    from_map = place.get("map_website", place["website"])
    place = background().check_one(place, website)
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
        url_for(
            "business.show_business", place_id=place_id, unsure=None if back or fits(place) else 1
        )
    )


@list_pages.get("/my-list")
def show_my_list() -> str:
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


@work_pages.get("/work")
def show_work() -> str:
    words, remote = request.args.get("words", "")[:200], "remote" in request.args
    projects = all_projects(db())
    return render_template(
        "work.html",
        projects=projects,
        project_statuses=PROJECT_STATUSES,
        today=today().isoformat(),
        words=words,
        remote=remote,
        found=None if is_demo() else find_jobs(words, remote),
        saved={project["link"] for project in projects},
    )


@work_pages.post("/work")
def add_work() -> BaseResponse:
    title, link, price = (
        " ".join(request.form.get(name, "").split())[:500] for name in ("title", "link", "price")
    )
    try:
        number = add_project(db(), title, link, price)
    except ValueError:
        abort(400)
    return redirect(url_for("work.show_work", _anchor=f"project-{number}"))


@work_pages.post("/work/<int:number>")
def change_work(number: int) -> BaseResponse:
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
    return redirect(url_for("work.show_work", _anchor=f"project-{number}"))
