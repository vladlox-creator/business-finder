# Business finder

[![Tests](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml/badge.svg)](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml)

Type a city and a kind of business. Get a clean Excel file with names, addresses, phones, websites and public emails, plus a CSV and a web page with search.

**[Open the example report](https://vladlox-creator.github.io/business-finder/)** · [Excel sample](docs/example/bristol-cafe.xlsx) · [CSV sample](docs/example/bristol-cafe.csv)

[![The report: how many cafes in Bristol have a phone, a website and an email, and a searchable list](docs/report.jpg)](https://vladlox-creator.github.io/business-finder/)

Built by Vladislav with AI assistance.

## What it does

- **Finds the businesses** in OpenStreetMap, the free map that anyone can edit: 28 kinds, from bakery to vet, and any other with `--tag`
- **Finds missing emails** on the websites of the businesses. For dentists in Berlin, that raised the number from 141 to 353
- **Keeps people private:** `info@` is saved, `anna.schmidt@` never is
- **Says why** when there is no email, for example "no website on the map"
- **Keeps no duplicates:** a business that is on the map as a point and as a building becomes one row with the details of both
- **Survives problems:** one broken website does not stop the others. Stop it with Ctrl+C and continue later
- **Is polite:** it obeys robots.txt, waits between pages, says who it is, and remembers answers so it doesn't ask twice
- **Is safe:** text from the internet can never run as a formula in Excel or as code in the web page, and a link on the map can't lead the program into your own network

## Example run

28 December 2026, about 5 minutes the first time and a second or two after that:

```
> python finder.py Berlin dentist
City: Berlin, Germany
On the map: 858. Skipped: 11 without a name, 2 repeated
Saved 845 businesses to results\berlin-dentist.xlsx, .csv and .html
  Address: 634 (75%)
  Phone: 505 (60%)
  Website: 484 (57%)
  Email: 353 (42%)
  Opening hours: 671 (79%)
Why there is no email:
  no website on the map: 353
  only addresses of people or other companies: 48
  no email on the website: 44
  the website did not answer: 30
  ...
```

## How accurate is it?

50 random rows from two cities, compared with the businesses' own websites. [Here is how](docs/accuracy.md):

| | Result |
|---|---|
| Emails that look like a person's or a web agency's | 0 of 30 |
| Emails that the website confirms | 25 of 30, the other 5 come from the map |
| Public emails on the websites that it finds | 25 of 31 |
| Phone numbers that the website confirms | 20 of 24, the other 4 could not be checked |
| Addresses that the website confirms | 39 of 47, 1 was different, 7 could not be checked |

## Run it

You need Python 3.11 or newer.

```
git clone https://github.com/vladlox-creator/business-finder.git
cd business-finder
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS and Linux
pip install -r requirements.txt

python finder.py Berlin dentist
python finder.py "Bristol, UK" cafe          # add the country if there are several
python finder.py Leeds "car repair" --limit 20   # a quick try
python finder.py Vienna --tag shop=toys      # any other kind from the map
python finder.py Berlin dentist --no-websites    # only what is on the map
```

Tests need no internet: `pip install -r requirements-dev.txt`, then `python -m pytest`.

## How it works

```
city name -> its border (Nominatim) -> businesses inside it (Overpass) -> no repeats
          -> emails from their websites -> Excel, CSV, web page
```

| File | What it does |
|---|---|
| `finder.py` | Starts everything, removes repeats, prints the report |
| `places.py` | Asks OpenStreetMap. A new kind of business needs one line |
| `emails.py` | Reads the websites and decides which address belongs to the business |
| `web.py` | Downloads pages politely and safely |
| `storage.py` | Remembers answers in `finder.db` |
| `export.py`, `report_template.html` | Write the files |

## Limits

- It knows only what people have added to the map. In some cities and kinds of business, many are missing
- Websites that build their text in the browser look empty to it
- It doesn't use Google Maps, LinkedIn or directories, because their rules don't allow it. It also doesn't decode addresses that a website hides from programs
- A public address is not a permission to send advertising. Check the rules of your country first, for example GDPR and the German UWG

## Data

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [Open Database License](https://opendatacommons.org/licenses/odbl/). If you publish a list made with this program, keep this credit and share the list under the same license. The searches use the public [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) services, which are for moderate use.

[MIT license](LICENSE) for the code.
