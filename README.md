# Business finder

[![Tests](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml/badge.svg)](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml)

Type any city in the world and a kind of business. Get a clean Excel file with names, addresses, phones, websites and public emails, plus a CSV and a web page with search.

**[Open the example report](https://vladlox-creator.github.io/business-finder/)** · [Excel sample](docs/example/salzburg-hotel.xlsx) · [CSV sample](docs/example/salzburg-hotel.csv)

[![The report: how many of the 142 hotels in Salzburg have a phone, a website and an email, and a searchable list](docs/report.jpg)](https://vladlox-creator.github.io/business-finder/)

There is also an app for people who build websites: it shows which businesses need a better one, and keeps your list with notes. **[Try the demo](https://vladlox-creator.github.io/business-finder/demo/)**, all businesses in it are invented.

[![The app: a list of cafes with what is wrong with their websites, next to a map](docs/app.jpg)](https://vladlox-creator.github.io/business-finder/demo/)

Built by Vladislav with AI assistance.

## What it does

- **It works for any city.** There are 29 kinds of business, from bakery to vet, and you can add others. The data comes from OpenStreetMap, the free map that anyone can edit. A second open source finds many more: 181 dentists in Nairobi instead of 25
- **It checks each row.** It opens the website of the business and compares the phone, address and email. Next to each one you see "confirmed on the website", "different on the website" or "not checked"
- **It finds missing emails and phones.** For dentists in Berlin, the list went from 141 emails to 356, and got 62 more phone numbers
- **It saves businesses, not people.** `info@` is saved, `anna.schmidt@` never is
- **It checks the websites too.** Is there a version for phones, a secure connection, a way to write or call? You see "needs work", "small fixes" or "fine", with the reasons
- **It warns about old entries.** You see "possibly closed" if the website is gone. If there is no email, the list says why

## Example run

29 December 2026, about 8 minutes the first time and a second or two after that:

```
> python finder.py Berlin dentist
City: Berlin, Germany
On the map: 858. Skipped: 11 without a name, 6 repeated
Saved 841 businesses to results\berlin-dentist.xlsx, .csv and .html
  Address: 634 (75%)
  Phone: 564 (67%)
  Website: 481 (57%)
  Email: 356 (42%)
  Opening hours: 668 (79%)
How sure the details are:
  Address confirmed on the website: 327
  Address not checked: 278
  ...
Why there is no email:
  no website known: 352
  only addresses of people or other companies: 45
  ...
```

## Different cities, different results

Dentists, 29 December 2026, only what is on the maps. "Both" means with `--overture`:

| City | Businesses: map / both | With a phone: map / both | With a website: map / both |
|---|---|---|---|
| Berlin | 841 / 2,553 | 60% / 89% | 57% / 70% |
| New York | 602 / 4,122 | 64% / 93% | 38% / 73% |
| São Paulo | 137 / 6,614 | 28% / 95% | 8% / 45% |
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

It prefers a missing email to a wrong one. After this test I added more business words and better rules for addresses, so it now finds more. The marks were not checked in a browser again.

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
python finder.py Berlin dentist --with-email     # only businesses with an email
python finder.py Leeds "car repair" --limit 20   # a quick try
python finder.py Vienna --tag shop=pet       # any other kind from the map
python finder.py Berlin dentist --no-websites    # only what is on the map
```

Or use it as an app in your browser:

```
python app.py          # then open http://127.0.0.1:5000
```

You see the progress, filter the list by how the websites are, look at it on a map and download it as Excel. Each business has a page for your status, notes and the date of the next contact. The app runs only on your computer. On the page Work you keep links to freelance projects. If [Job Scraper](https://github.com/vladlox-creator/job-scraper) is in the folder next to this one, you see its open jobs there too. Your lists are in `app.db`: copy that file to keep a backup. To use it on a web server, read the first lines of `app.py`: it needs a password in front of it.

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
| `websites.py` | Reads the websites and compares them with the map |
| `emails.py` | Decides which email belongs to the business |
| `words.py` | Lists of words, for example what a business email starts with. Add your language here |
| `check.py` | Compares phones and addresses with the website |
| `score.py` | Finds problems of a website and gives them points |
| `web.py` | Downloads pages politely and safely |
| `app.py`, `templates`, `static` | The app in the browser |
| `jobs.py` | Reads the open jobs of Job Scraper |
| `demo.py` | Builds the public demo in `docs/demo`. Run it again after changing a page |
| `background.py` | Runs a search for the app, one at a time |
| `appdata.py` | Remembers the searches of the app in `app.db` |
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

The searches use the public [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) services, which are for moderate use. To use other servers, set their addresses before you start the program:

```
$env:NOMINATIM_URL = "https://nominatim.example.com"                  # Windows PowerShell
$env:OVERPASS_URL = "https://overpass.example.com/api/interpreter"
export NOMINATIM_URL=https://nominatim.example.com                    # macOS and Linux
export OVERPASS_URL=https://overpass.example.com/api/interpreter
```

[MIT license](LICENSE) for the code. The map in the app is made with [Leaflet](https://leafletjs.com) (BSD-2-Clause, in `static/leaflet`).
