"""Read a list that you already have, a CSV or Excel file, so its businesses can be checked."""

import csv
import hashlib
import io
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from business_finder.check import simplify
from business_finder.places import clean_phone, clean_website
from business_finder.rows import OWN_LIST, Place

KIND = "own list"  # instead of cafe or dentist
MOST_ROWS = 5000
MOST_BYTES = 50_000_000  # an Excel file is packed, and a small one can hide a very big one

# How people call the columns. The names are compared without capitals, accents and signs
COLUMNS = {
    "name": "name, business, business name, company, company name, firma, firmenname, nom, nombre, "
    "nome, naziv, naam, nazwa",
    "address": "address, street, street address, address 1, address line 1, adresse, strasse, "
    "straße, direccion, indirizzo, endereco, adres, adresa, ulica",
    "postcode": "postcode, post code, postal code, zip, zip code, zipcode, plz, postleitzahl, "
    "code postal, codigo postal, cap",
    "city": "city, town, ort, stadt, ville, ciudad, citta, cidade, plaats, miasto, grad",
    "country": "country, land, pays, pais, paese, kraj, zemlja",
    "phone": "phone, phone number, telephone, telephone number, tel, mobile, telefon, telefono, "
    "telefone, telefoon, telefonnummer",
    "website": "website, web site, web, url, site, homepage, webseite, internet, sitio web, sito, "
    "strona",
    "email": "email, e mail, mail, email address, e mail address, correo",
}
FIELDS = {simplify(name): field for field, names in COLUMNS.items() for name in names.split(",")}
COUNTRIES = {
    "uk": "gb", "united kingdom": "gb", "great britain": "gb", "england": "gb", "scotland": "gb",
    "wales": "gb", "ireland": "ie", "usa": "us", "united states": "us", "canada": "ca",
    "australia": "au", "new zealand": "nz", "germany": "de", "deutschland": "de", "austria": "at",
    "osterreich": "at", "switzerland": "ch", "schweiz": "ch", "france": "fr", "spain": "es",
    "espana": "es", "portugal": "pt", "italy": "it", "italia": "it", "netherlands": "nl",
    "nederland": "nl", "belgium": "be", "denmark": "dk", "danmark": "dk", "norway": "no",
    "norge": "no", "sweden": "se", "sverige": "se", "finland": "fi", "poland": "pl",
    "polska": "pl", "czechia": "cz", "serbia": "rs", "srbija": "rs", "croatia": "hr",
    "hrvatska": "hr", "slovenia": "si", "hungary": "hu", "romania": "ro", "greece": "gr",
}  # fmt: skip


def list_title(name: str) -> str:
    return f"Your list: {Path(name).stem}"


def read_list(name: str, data: bytes) -> list[Place]:
    """Return the businesses in a file. Raise ValueError with a text for the person who sent it."""
    rows = read_excel(data) if Path(name).suffix.lower() == ".xlsx" else read_csv(data)
    header = [FIELDS.get(simplify(cell), "") for cell in next(rows, [])]
    if "name" not in header:
        raise ValueError(
            'No column with the name of the business. Call it "name" and put it in the first row'
        )
    places: dict[str, Place] = {}
    for row in rows:
        cells: dict[str, str] = {}
        for field, text in zip(header, row, strict=False):
            if field and not cells.get(field):
                cells[field] = " ".join(text.split())[:500]
        if cells.get("name"):
            place = make_place(cells)
            places[place["id"]] = place  # the same line twice is one business
        if len(places) > MOST_ROWS:
            raise ValueError(f"A list can have up to {MOST_ROWS:,} businesses. Split it")
    if not places:
        raise ValueError("The list has no businesses")
    return list(places.values())


def read_csv(data: bytes) -> Iterator[list[str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:  # older versions of Excel
        text = data.decode("cp1252", errors="replace")
    first = text.split("\n", 1)[0]
    sign = max(",;\t", key=first.count)
    try:
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=sign)
    except csv.Error as problem:
        raise ValueError("This is not a CSV or Excel file") from problem


def read_excel(data: bytes) -> Iterator[list[str]]:
    """Read the first sheet."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as packed:
            if sum(part.file_size for part in packed.infolist()) > MOST_BYTES:
                raise ValueError("The Excel file is too big")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        rows = book.worksheets[0].iter_rows(values_only=True)
    except (zipfile.BadZipFile, KeyError, IndexError, OSError) as problem:
        raise ValueError("The Excel file cannot be read. Save it as CSV and try again") from problem
    for row in rows:
        yield [as_text(cell) for cell in row]


def as_text(cell: Any) -> str:
    """Excel makes a number of a postcode: 10115.0"""
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    return "" if cell is None else str(cell)


def make_place(cells: dict[str, str]) -> Place:
    country = simplify(cells.get("country", ""))
    number = hashlib.sha256(repr(sorted(cells.items())).encode()).hexdigest()[:16]
    return {
        "id": f"own/{number}",
        "name": cells["name"],
        "other_names": [],
        "kind": "business",
        "address": cells.get("address", ""),
        "postcode": cells.get("postcode", ""),
        "city": cells.get("city", ""),
        "country": COUNTRIES.get(country, country if len(country) == 2 else ""),
        "phone": clean_phone(cells.get("phone", "")),
        "website": clean_website(cells.get("website", "")),
        "map_email": cells.get("email", ""),
        "opening_hours": "",
        "latitude": 0.0,  # unknown, and no business is there: it is in the sea near Africa
        "longitude": 0.0,
        "map_link": "",
        "nearest_address": "",
        "chain": False,
        "source": OWN_LIST,
    }
