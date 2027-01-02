"""Save the businesses as an Excel file, a CSV file and a web page."""

import base64
import csv
import io
import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

from business_finder.changes import GROUPS as GROUPS_OF_CHANGES
from business_finder.grade import built_with, grade
from business_finder.links import call_links, form_link, write_link
from business_finder.rows import Place
from business_finder.score import explain, lead
from business_finder.trust import trust

FIELDS = [
    "name",
    "address",
    "nearest_address",
    "postcode",
    "city",
    "phone",
    "email",
    "contact_form",
    "facebook",
    "instagram",
    "website",
    "grade",
    "score",
    "fix_first",
    "built_with",
    "booking",
    "ads",
    "contact",
    "reason",
    "open",
    "why_open",
    "opening_hours",
    "address_status",
    "phone_status",
    "email_status",
    "checked_on",
    "remarks",
    "note",
    "website_check",
    "website_points",
    "website_problems",
    "latitude",
    "longitude",
    "map_link",
    "source",
]
WIDTHS = {
    "name": 40,
    "address": 32,
    "nearest_address": 32,
    "contact_form": 40,
    "facebook": 40,
    "instagram": 40,
    "phone": 24,
    "email": 34,
    "website": 40,
    "fix_first": 44,
    "built_with": 20,
    "booking": 18,
    "ads": 20,
    "opening_hours": 30,
    "note": 34,
    "contact": 18,
    "open": 16,
    "why_open": 44,
    "reason": 50,
    "address_status": 24,
    "phone_status": 24,
    "email_status": 24,
    "remarks": 44,
    "website_check": 20,
    "website_problems": 60,
    "map_link": 46,
    "source": 34,
}
GROUPS = {
    "ready": "Ready to contact",
    "no contact": "No contact yet",
    "not sure": "Not sure if open",
    "skipped": "Others",
}
# Whoever gets a list must see where the data comes from. The licenses ask for it
SOURCES = {
    "Data from": "OpenStreetMap contributors, https://www.openstreetmap.org/copyright",
    "Details from": "Overture Maps, https://docs.overturemaps.org/attribution/",
    "UK food register": "Food Standards Agency, Open Government Licence v3.0, "
    "https://ratings.food.gov.uk/open-data",
    "French register": "Sirene, INSEE, Licence Ouverte 2.0, "
    "https://recherche-entreprises.api.gouv.fr",
    "Danish register": "Fødevarestyrelsen, https://www.findsmiley.dk",
    "Norwegian register": "Mattilsynet, NLOD, https://smilefjes.mattilsynet.no",
    "New York register": "DOHMH, NYC Open Data, https://data.cityofnewyork.us/d/43nn-pn8j",
    "License": "Open Database License (ODbL)",
}
TEMPLATE = Path(__file__).with_name("report_template.html")
FONT = Path(__file__).with_name("static") / "fonts" / "overpass-latin.woff2"


def with_reason(place: Place) -> dict[str, Any]:
    """Add what the app shows.

    If you can contact the business, and why. "Others" can be a chain, or closed.
    """
    _, reason, detail = explain(place)
    sure, why = trust(place)
    mark = grade(place) or {"letter": "", "score": "", "fixes": []}
    return {
        "nearest_address": "",
        "contact_form": "",
        "facebook": "",
        "instagram": "",
        **place,
        "latitude": place["latitude"] or "",  # your own list has no positions
        "longitude": place["longitude"] or "",
        "grade": mark["letter"],
        "score": mark["score"],
        "fix_first": ", ".join(title for title, _ in mark["fixes"][:3]),
        "built_with": built_with(place),
        "booking": ", ".join(place.get("booking", [])),
        "ads": ", ".join(place.get("ads", [])),
        "contact": GROUPS[lead(place)],
        "open": sure,
        "why_open": why,
        "reason": ". ".join(filter(None, (reason, detail))),
    }


def csv_safe(value: object) -> object:
    """Put ' before = + - @ so Excel shows the text instead of running a formula.

    Also after ";", because Excel splits cells there in some countries. A plain phone number like
    +49 30 123 stays as it is: it cannot do anything, and other programs need the real number.
    """
    if isinstance(value, str) and not re.fullmatch(r"\+\d[\d ()/.,+-]*", value):
        return re.sub(r"(^|;\s*)(?=[=+\-@\t\r])", r"\1'", value)
    return value


def save_csv(places: list[Place], path: str | Path) -> None:
    # utf-8-sig tells Excel that the file is UTF-8
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(
            {key: csv_safe(value) for key, value in with_reason(place).items()} for place in places
        )


def save_json(places: list[Place], summary: dict[str, Any], path: str | Path) -> None:
    """For other programs: the same columns as in the CSV, but numbers stay numbers."""
    rows = [{field: row[field] for field in FIELDS} for row in map(with_reason, places)]
    data = {"search": summary["title"], "sources": SOURCES, "businesses": rows}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def add_table(sheet: Worksheet, header: list[str], rows: Iterable[Sequence[Any]]) -> None:
    """Write rows of plain values. Text is always saved as text, never as a formula."""
    sheet.append(header)
    for number, row in enumerate(rows, start=2):
        for column, value in enumerate(row, start=1):
            if isinstance(value, str):
                value = ILLEGAL_CHARACTERS_RE.sub("", value)[
                    :32_000
                ]  # Excel allows no longer texts
            cell = sheet.cell(number, column, value)
            cell.font = Font(name="Arial", size=10)
            if isinstance(value, str):
                cell.data_type = "s"
                if re.match(r"https?://", value) and len(value) < 2_000:
                    cell.hyperlink = value
                    cell.font = Font(name="Arial", size=10, color="0563C1", underline="single")
    for cell in sheet[1]:
        cell.font = Font(name="Arial", size=10, bold=True)
    sheet.freeze_panes = "A2"  # the header stays visible


def save_excel(
    places: list[Place],
    summary: dict[str, Any],
    path: str | Path | io.BytesIO,
    since: str = "",
    changes: Sequence[dict[str, str]] = (),
) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Businesses"
    add_table(
        sheet,
        [field.replace("_", " ").capitalize() for field in FIELDS],
        [[place[field] for field in FIELDS] for place in map(with_reason, places)],
    )
    for cell, field in zip(sheet[1], FIELDS, strict=True):
        sheet.column_dimensions[cell.column_letter].width = WIDTHS.get(field, 13)
    sheet.auto_filter.ref = sheet.dimensions

    if changes:
        sheet = book.create_sheet("Changes")
        rows = [[GROUPS_OF_CHANGES[change["group"]], change["name"]] for change in changes]
        add_table(sheet, [f"Since {since[:10]}", "Business"], rows)
        sheet.column_dimensions["A"].width, sheet.column_dimensions["B"].width = 32, 40

    sheet = book.create_sheet("Summary")
    add_table(
        sheet,
        ["What", "Name", "Number"],
        [["Search", summary["title"], summary["businesses"]]]
        + [["With", name, count] for name, count in summary["filled"]]
        + [
            [f"{name}: how sure", status, count]
            for name, counts in summary["checks"]
            for status, count in counts
        ]
        + [["Website", check, count] for check, count in summary["websites"]]
        + [["No email because", reason, count] for reason, count in summary["reasons"]]
        + [[what, text, None] for what, text in SOURCES.items()],
    )
    for letter, width in zip("ABC", (18, 60, 12)):
        sheet.column_dimensions[letter].width = width
    book.save(path)


def save_html(places: list[Place], summary: dict[str, Any], path: str | Path) -> None:
    """One file that works without the internet. The page builds itself from the data inside."""
    shown = [
        "name",
        "address",
        "postcode",
        "city",
        "phone",
        "email",
        "website",
        "map_link",
        "address_status",
        "phone_status",
        "email_status",
        "remarks",
        "nearest_address",
    ]
    data = {
        "summary": summary,
        "places": [
            {
                **{key: place.get(key, "") for key in shown},
                "group": lead(place),
                "reason": explain(place),
                "open": trust(place),
                "calls": call_links(place["phone"]),
                "write": write_link(place["email"]),
                "form": form_link(place),
            }
            for place in places
        ],
    }
    # "<" could end the script block early, so a name like "</script>" would break the page
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    font = base64.b64encode(FONT.read_bytes()).decode()
    page = TEMPLATE.read_text(encoding="utf-8").replace("{{FONT}}", font).replace("{{DATA}}", text)
    Path(path).write_text(page, encoding="utf-8")
