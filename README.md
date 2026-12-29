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
- **Checks every row:** it compares the phone, address and email with the business's own website and writes next to each one "confirmed on the website", "different on the website" or "not checked", with the date
- **Finds what is missing** on those websites. For dentists in Berlin, it raised the number of emails from 141 to 355 and added 63 phone numbers
- **Keeps people private:** `info@` is saved, `anna.schmidt@` never is
- **Says why** when there is no email, for example "no website known"
- **Warns about old entries:** "possibly closed" if the website no longer exists, and "may belong to another business" if nothing on it matches
- **Keeps no duplicates:** a business that is on the map as a point and as a building becomes one row with the details of both. So do the doctors of one practice, if the address and the phone or website are the same
- **Survives problems:** one broken website does not stop the others. Stop it with Ctrl+C and continue later
- **Is polite:** it obeys robots.txt, waits between pages, says who it is, and remembers answers so it doesn't ask twice
- **Is safe:** text from the internet can never run as a formula in Excel or as code in the web page, and a link on the map can't lead the program into your own network

## Example run

29 December 2026, about 8 minutes the first time and a second or two after that:

```
> python finder.py Berlin dentist
City: Berlin, Germany
On the map: 858. Skipped: 11 without a name, 6 repeated
Saved 841 businesses to results\berlin-dentist.xlsx, .csv and .html
  Address: 633 (75%)
  Phone: 565 (67%)
  Website: 481 (57%)
  Email: 355 (42%)
  Opening hours: 668 (79%)
How sure the details are:
  Address confirmed on the website: 330
  Address not checked: 276
  ...
Why there is no email:
  no website known: 352
  only addresses of people or other companies: 47
  ...
```

## Different cities, different results

Dentists, 29 December 2026, only what is on the maps. "Both" means with `--overture`:

| City | Businesses: map / both | With a phone: map / both | With a website: map / both |
|---|---|---|---|
| Berlin | 841 / 2,553 | 60% / 89% | 57% / 70% |
| New York | 602 / 4,122 | 64% / 93% | 38% / 73% |
| São Paulo | 137 / 6,618 | 28% / 95% | 8% / 45% |
| Tokyo | 2,641 / 8,329 | 14% / 79% | 6% / 54% |
| Belgrade | 128 / 559 | 52% / 87% | 26% / 54% |
| Nairobi | 25 / 181 | 8% / 86% | 12% / 53% |

In a small test with 40 businesses per city, both sources and the websites together gave an email for 65% in Nairobi, 42% in Belgrade and New York, 32% in Berlin, 28% in São Paulo and only 10% in Tokyo.

More is not always better: Overture has more old entries. For a short, clean list, use the map alone.

## How accurate is it?

200 random rows from two places that were not used while building it: restaurants in Lyon and hairdressers in Melbourne, each opened in a real browser. [Here is how](docs/accuracy.md):

| | Result |
|---|---|
| Phones and addresses marked "confirmed" that are really on the website | 143 of 143 |
| Emails that look like a person's or a web agency's | 0 of 46 |
| Emails that the website shows too | 26 of 46, the others come from the map |
| Business emails on the websites that it finds | 26 of 54 |
| Websites that no longer exist | 10% from OpenStreetMap, 23% from Overture |

It prefers a missing email to a wrong one.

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
          -> compare with their websites -> Excel, CSV, web page
```

| File | What it does |
|---|---|
| `finder.py` | Starts everything, removes repeats, prints the report |
| `places.py` | Asks OpenStreetMap. A new kind of business needs one line |
| `overture.py` | Asks Overture Maps and joins both lists |
| `emails.py` | Reads the websites and decides which email belongs to the business |
| `check.py` | Compares phones and addresses with the website |
| `web.py` | Downloads pages politely and safely |
| `storage.py` | Remembers answers in `finder.db` |
| `export.py`, `report_template.html` | Write the files |

## Limits

- It knows only what is in the open data. In some cities and kinds of business, many are missing
- Very big searches can be too much for the free map service. Then it says so, and you can search one district
- If a practice is named after its owner, its public address can contain that name
- It knows the usual words for a business email in English, German, French, Spanish, Portuguese, Italian, Dutch and Polish. In other languages it finds fewer emails
- Websites that build their text in the browser look empty to it, so their rows stay "not checked"
- "Different on the website" can also mean that a street is written in another way. Look at those rows yourself
- It doesn't use Google Maps, LinkedIn or directories, because their rules don't allow it. It also doesn't decode addresses that a website hides from programs
- A public address is not a permission to send advertising. Check the rules of your country first, for example GDPR and the German UWG

## Data

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [Open Database License](https://opendatacommons.org/licenses/odbl/). If you publish a list made with this program, keep this credit and share the list under the same license. With `--overture`, the list also has data from [Overture Maps](https://docs.overturemaps.org/attribution/) (Meta, Microsoft, Foursquare and others, under CDLA-Permissive-2.0, Apache-2.0 or CC0). Each row names its source and license.

The searches use the public [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) services, which are for moderate use.

[MIT license](LICENSE) for the code.
