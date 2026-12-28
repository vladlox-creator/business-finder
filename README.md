# Business finder

[![Tests](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml/badge.svg)](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml)

Type any city in the world and a kind of business. Get a clean Excel file with names, addresses, phones, websites and public emails, plus a CSV and a web page with search.

**[Open the example report](https://vladlox-creator.github.io/business-finder/)** · [Excel sample](docs/example/bristol-cafe.xlsx) · [CSV sample](docs/example/bristol-cafe.csv)

[![The report: how many cafes in Bristol have a phone, a website and an email, and a searchable list](docs/report.jpg)](https://vladlox-creator.github.io/business-finder/)

Built by Vladislav with AI assistance.

## What it does

- **Finds the businesses** in OpenStreetMap, the free map that anyone can edit: 28 kinds, from bakery to vet, and any other with `--tag`
- **Finds many more** with `--overture`, a second open source: 181 dentists in Nairobi instead of 25
- **Never guesses the city:** it shows which Paris it uses, and asks which Springfield you mean. `Београд` and `東京` work too
- **Finds missing emails** on the websites of the businesses. For dentists in Berlin, that raised the number from 141 to 354
- **Keeps people private:** `info@` is saved, `anna.schmidt@` never is
- **Says why** when there is no email, for example "no website known"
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
  Email: 354 (42%)
  Opening hours: 671 (79%)
Why there is no email:
  no website known: 353
  only addresses of people or other companies: 48
  no email on the website: 46
  the website did not answer: 27
  ...
```

## Different cities, different results

Dentists, 29 December 2026. "Both" means with `--overture`:

| City | Businesses: map / both | With a phone: map / both | With a website: map / both |
|---|---|---|---|
| Berlin | 845 / 2,571 | 60% / 89% | 57% / 70% |
| New York | 603 / 4,128 | 64% / 93% | 38% / 73% |
| São Paulo | 137 / 6,618 | 28% / 95% | 8% / 45% |
| Tokyo | 2,641 / 8,330 | 14% / 79% | 6% / 54% |
| Belgrade | 128 / 559 | 52% / 87% | 26% / 54% |
| Nairobi | 25 / 181 | 8% / 86% | 12% / 53% |

In a small test with 40 businesses per city, both sources and the websites together gave an email for 65% in Nairobi, 42% in Belgrade and New York, 32% in Berlin, 28% in São Paulo and only 10% in Tokyo.

More is not always better: Overture has more old entries, and sometimes one row for each doctor of the same practice. For a short, clean list, use the map alone.

## How accurate is it?

50 random rows from two cities without `--overture`, compared with the businesses' own websites. [Here is how](docs/accuracy.md):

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
python finder.py Nairobi hotel --overture    # search the second source too
python finder.py Leeds "car repair" --limit 20   # a quick try
python finder.py Vienna --tag shop=toys      # any other kind from the map
python finder.py Berlin dentist --no-websites    # only what is on the map
```

Tests need no internet: `pip install -r requirements-dev.txt`, then `python -m pytest`.

## How it works

```
city name -> its border (Nominatim) -> businesses inside it (Overpass, Overture) -> no repeats
          -> emails from their websites -> Excel, CSV, web page
```

| File | What it does |
|---|---|
| `finder.py` | Starts everything, removes repeats, prints the report |
| `places.py` | Asks OpenStreetMap. A new kind of business needs one line |
| `overture.py` | Asks Overture Maps and joins both lists |
| `emails.py` | Reads the websites and decides which address belongs to the business |
| `web.py` | Downloads pages politely and safely |
| `storage.py` | Remembers answers in `finder.db` |
| `export.py`, `report_template.html` | Write the files |

## Limits

- It knows only what is in the open data. In some cities and kinds of business, many are missing
- Very big searches can be too much for the free map service. Then it says so, and you can search one district
- If a practice is named after its owner, its public address can contain that name
- Websites that build their text in the browser look empty to it
- It doesn't use Google Maps, LinkedIn or directories, because their rules don't allow it. It also doesn't decode addresses that a website hides from programs
- A public address is not a permission to send advertising. Check the rules of your country first, for example GDPR and the German UWG

## Data

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [Open Database License](https://opendatacommons.org/licenses/odbl/). If you publish a list made with this program, keep this credit and share the list under the same license. With `--overture`, the list also has data from [Overture Maps](https://docs.overturemaps.org/attribution/) (Meta, Microsoft, Foursquare and others, under CDLA-Permissive-2.0, Apache-2.0 or CC0). Each row names its source and license.

The searches use the public [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) services, which are for moderate use.

[MIT license](LICENSE) for the code.
