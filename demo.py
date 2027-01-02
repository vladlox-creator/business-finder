"""Build the public demo: the pages of the app as plain files, with invented businesses.

Run: python demo.py                              It writes docs/demo and the example report, which
GitHub Pages shows python demo.py ../projects/finder /finder   Another folder, and where that is on
the web
"""

import argparse
import re
import shutil
import tempfile
from contextlib import closing
from datetime import date
from pathlib import Path

from business_finder.app import create_app
from business_finder.appdata import (
    add_project,
    change_project,
    open_app_db,
    save_search,
    save_to_list,
)
from business_finder.export import save_csv, save_excel, save_html
from business_finder.finder import summarize
from business_finder.score import WARNING, by_group, rate

HERE = Path(__file__).parent
ROOT = "/business-finder/demo"  # where the demo is on the web
TODAY = date(2026, 12, 30)  # in the demo it is always this day, or everything would be late soon
CITY = {
    "name": "Bristol",
    "country_name": "United Kingdom",
    "full_name": "Bristol, England, United Kingdom",
}
PHONES, SECURE, CONTACT = (
    "no version for phones",
    "no secure connection",
    "no way to write, call or book",
)
YEAR, TITLE, DESCRIPTION = (
    "old copyright year",
    "no useful title",
    "no description for search engines",
)
GONE, SOCIAL = "the website no longer exists", "the link is a social network or a directory"
NO_WEBSITE, NO_ANSWER = "no website known", "the website did not answer"

# Invented names, with the problems of the website, or with the reason why there is nothing to
# check.
# The shares are like in a real search: most businesses have no problem, or no website and no
# contact on the map
CAFES = [
    ("The Paper Kettle", [PHONES, SECURE, YEAR]),
    ("Biscuit & Bolt", [PHONES, CONTACT]),
    ("Nine Teaspoons", GONE),
    ("Marmalade Junction", SOCIAL),
    ("Oat Street Social", NO_WEBSITE),
    ("Sunday Saucer", WARNING),
    ("Copper Spoon Lane", SOCIAL),
    ("Lantern Yard Coffee", [DESCRIPTION]),
    ("Crumbs on Canvas", [DESCRIPTION]),
    ("Second Cup Library", [TITLE, DESCRIPTION]),
    ("Bramble Desk Cafe", [YEAR]),
    ("Velvet Crumpet", NO_ANSWER),
    ("Gravel & Cream", NO_ANSWER),
    ("The Borrowed Ladle", NO_ANSWER),
    ("The Upside Down Mug", []),
    *(
        (name, [])
        for name in (
            "The Quiet Whisk",
            "Pigeon & Plum Cafe",
            "Fox Under Table",
            "Teapot Parliament",
            "The Mended Saucepan",
            "Clementine Shelf",
            "Porridge & Prose",
            "The Polite Badger",
            "Window Seat Eleven",
            "Thimble & Toast",
            "Cardigan Coffee Rooms",
            "The Slow Umbrella",
            "Pocketful of Scones",
            "Harbour Button Cafe",
            "The Tin Elephant",
            "Rhubarb Post Office",
        )
    ),
    *(
        (name, NO_WEBSITE)
        for name in (
            "Toast Harbour Rooms",
            "The Folded Napkin",
            "Butter Lane Bench",
            "The Spare Teacup",
            "Mustard Door Cafe",
            "Jam Before Noon",
            "The Crooked Croissant",
            "Lemon Ladder",
            "Buttonhole Brunch",
            "The Second Sandwich",
            "Walnut Whistle",
            "Corner of Cocoa",
            "The Rainy Muffin",
            "Paperclip Pantry",
            "Turnip & Tea",
            "Doormat Deli Cafe",
        )
    ),
]
HAIRDRESSERS = [
    ("Comb & Compass", [PHONES, SECURE, CONTACT, YEAR]),
    ("Curl Observatory", SOCIAL),
    ("Loose Ends Studio", GONE),
    ("Ribbon & Razor Room", [DESCRIPTION]),
    ("Parting Words Hair", [YEAR]),
    ("The Patient Scissors", NO_ANSWER),
    *(
        (name, [])
        for name in (
            "The Tidy Fringe",
            "Halo Street Hair",
            "Mirror & Marigold",
            "The Calm Clipper",
            "Ponytail Bureau",
            "Velcro & Vanity",
            "The Feather Desk",
            "Tangle Town Hall",
        )
    ),
    *(
        (name, NO_WEBSITE)
        for name in (
            "Snip Lantern",
            "Bob & Weave Parlour",
            "The Left Parting",
            "Hairpin Harbour",
            "Rinse & Rhyme",
            "The Wooden Comb Club",
            "Shampoo Semaphore",
            "The Copper Curler",
            "Split Ends Society",
        )
    ),
]
CHAINS = {"The Upside Down Mug"}
NO_ADDRESS = {"Oat Street Social", "The Folded Napkin"}
NEIGHBOURS = {
    "Marmalade Junction": "Blue Kettle Pizza",
    "The Rainy Muffin": "Umbrella Noodles",
}  # there now
# Without a website, few businesses have a phone on the map
PHONES_ON_THE_MAP = {
    "Nine Teaspoons",
    "Sunday Saucer",
    "Marmalade Junction",
    "Oat Street Social",
    "Curl Observatory",
    "Velvet Crumpet",
}
MY_LIST = {
    "The Paper Kettle": (
        "contacted",
        "Showed them a first sketch. They want to think about it.",
        "2026-12-30",
    ),
    "Biscuit & Bolt": ("interested", "Needs a menu and a booking form.", "2026-12-28"),
    "Nine Teaspoons": ("new", "Is it still open? Walk past and look.", "2026-12-31"),
    "Marmalade Junction": ("new", "", ""),
    "Lantern Yard Coffee": ("contacted", "Sent an email with two ideas.", "2027-01-08"),
    "Curl Observatory": ("contacted", "", ""),
    "Comb & Compass": ("won", "Five pages, starts in February.", ""),
    "Velvet Crumpet": ("do not contact", "Asked me not to write again.", ""),
}
PROJECTS = [
    (
        "Three pages for a dog school",
        "350 EUR",
        "applied",
        "Sent two examples of my work.",
        "2027-01-06",
    ),
    (
        "Make an online shop faster",
        "",
        "talking",
        "Call at 15:00. Ask who can change the hosting.",
        "2027-01-05",
    ),
    ("Move a blog to a new address", "120 EUR", "won", "", ""),
    ("A booking form for a boat trip", "200 EUR", "found", "", ""),
]


def technology(number, problems):
    """Invent what a website is built with and what its pages show."""
    builder = ("WordPress", "Wix", "WordPress", "", "Squarespace", "WordPress", "Jimdo")[number % 7]
    version = ("7.2", "5.8", "7.1")[number % 3] if builder == "WordPress" else ""
    return {
        "builder": builder,
        "version": version,
        "old_version": version == "5.8",
        "booking": ["Fresha"] if number % 9 == 2 else [],
        "ads": ["Google Ads"] if number % 8 == 3 else [],
        "shows": {
            "phone": CONTACT not in problems,
            "writing": CONTACT not in problems and number % 3 != 0,
        },
    }


def invent(kind, number, name, website):
    """Return one business.

    The phone numbers are reserved for films, and .example is never a real address. There is no link
    to the website, because there is nothing to open.
    """
    address = "".join(letter for letter in name.lower() if letter.isalpha()) + ".example"
    read = isinstance(website, list)
    shown = (
        read and CONTACT not in website
    )  # then the website also shows the phone, and sometimes an email
    result = {
        "note": "" if read else website,
        "remarks": [],
        **({"problems": website} if read else {}),
    }
    phone = f"+44 117 496 {len(kind) * 40 + number:04}" if read or name in PHONES_ON_THE_MAP else ""
    both, street = shown or number % 4 != 3, f"{number * 7 + 3} Example Street"
    # The official register has only food. In the demo it is invented too, like everything else here
    found = {
        "id": str(number),
        "checked": f"2026-{number % 9 + 1:02}-12",
        "closed": "",
        "no_ads": False,
    }
    register = {} if kind != "cafe" else found if both else {"other": NEIGHBOURS.get(name, "")}
    return {
        "id": f"{kind}/{number + 1}",
        "name": name,
        "kind": kind,
        "address": "" if name in NO_ADDRESS else street,
        "nearest_address": street if name in NO_ADDRESS else "",
        "register": register,
        "postcode": "",
        "city": "Bristol",
        "phone": phone,
        "email": f"hello@{address}" if shown and number % 3 else "",
        "website": "",
        "on_both_maps": both,
        "edited": f"{2026 - number % 5}-06-01",
        "opening_hours": "Mo-Sa 09:00-17:00" if number % 2 else "",
        "chain": name in CHAINS,
        "address_status": "confirmed on the website" if shown and name not in NO_ADDRESS else "",
        "email_status": "from the website" if shown and number % 3 else "",
        "phone_status": "confirmed on the website"
        if shown
        else "from the map only"
        if phone
        else "",
        "map_link": "",
        **(technology(number, website) if read else {}),
        "checked_on": TODAY.isoformat() if read else "",
        "note": result["note"],
        "remarks": "",
        "latitude": 51.4545 + (number * 37 % 23 - 11) / 900,
        "longitude": -2.5879 + (number * 53 % 29 - 14) / 600,
        **rate(result),
    }


def build(target, root=ROOT):
    """Write every page of the demo to the target folder. An old demo there is deleted first."""
    target = Path(target)
    if (
        target.exists()
        and any(target.iterdir())
        and not (target / "static" / "progress.js").is_file()
    ):
        raise FileExistsError(f"{target} has other files, so nothing was written")
    with tempfile.TemporaryDirectory() as folder:
        addresses = ["/", "/my-list", "/work"]
        with closing(open_app_db(Path(folder) / "app.db")) as db:
            for kind, names in (("cafe", CAFES), ("hairdresser", HAIRDRESSERS)):
                places = [invent(kind, number, *row) for number, row in enumerate(names)]
                addresses.append(f"/search/{save_search(db, CITY, kind, places, finished=True)}")
                addresses += [f"/business/{place['id']}" for place in places]
                for place in places:
                    if place["name"] in MY_LIST:
                        save_to_list(db, place, *MY_LIST[place["name"]])
            with db:
                db.execute("UPDATE searches SET saved_at = ?", (TODAY.isoformat(),))
            for number, (title, price, *rest) in enumerate(PROJECTS):
                change_project(
                    db, add_project(db, title, f"https://projects.example/{number}", price), *rest
                )
        client = create_app(folder, demo=True, today=lambda: TODAY).test_client()
        shutil.rmtree(target, ignore_errors=True)
        for address in addresses:
            page = client.get(address, base_url=f"http://localhost{root}")
            if page.status_code != 200:
                raise RuntimeError(f"{address} answered {page.status_code}")
            file = target / address.strip("/") / "index.html"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(page.text, encoding="utf-8", newline="\n")
        shutil.copytree(HERE / "business_finder" / "static", target / "static")
    return len(addresses)


def build_report(docs):
    """Write the example of the three files that finder.py saves, with the invented cafes."""
    (docs / "example").mkdir(parents=True, exist_ok=True)
    places = []
    for number, (name, website) in enumerate(CAFES):
        place = {**invent("cafe", number, name, website), "source": "invented"}
        if (
            website != NO_WEBSITE
        ):  # without https:// it is no link, because there is nothing to open
            place["website"] = (
                "".join(letter for letter in name.lower() if letter.isalpha()) + ".example"
            )
        places.append(place)
    places.sort(key=by_group)
    summary = summarize("Cafes in Bristol, an example with invented businesses", places)
    save_excel(places, summary, docs / "example" / "bristol-cafe.xlsx")
    save_csv(places, docs / "example" / "bristol-cafe.csv")
    save_html(places, summary, docs / "index.html")
    page = (docs / "index.html").read_text(encoding="utf-8")
    page, changed = re.subn(
        r'<p class="muted">Data ©.*?</p>',
        '<p class="muted">All businesses in this report are '
        'invented. A real one looks the same. <a href="demo/">Try the app</a></p>',
        page,
        count=1,
    )
    if not changed:
        raise RuntimeError("the report does not say that the businesses are invented")
    (docs / "index.html").write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?", default=HERE / "docs" / "demo")
    parser.add_argument("root", nargs="?", default=ROOT)
    args = parser.parse_args()
    print(f"Wrote {build(args.folder, args.root)} pages to {args.folder}")
    if args.folder == HERE / "docs" / "demo":
        build_report(HERE / "docs")
