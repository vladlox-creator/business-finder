# Business Finder

[![Tests](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml/badge.svg)](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml) [![PyPI](https://img.shields.io/pypi/v/business-finder)](https://pypi.org/project/business-finder/)

**In one sentence:** you type a city and a kind of business, for example "Graz, restaurant", and get an Excel list with phones, public emails, and which of them have no website or a broken one.

**[Try the demo](https://vladlox-creator.github.io/business-finder/demo/)** (all businesses in both are invented) · [See an example report](https://vladlox-creator.github.io/business-finder/)

[![The app: a list of cafes that are confirmed open, with why to contact them, their phone numbers and a status](https://raw.githubusercontent.com/vladlox-creator/business-finder/main/docs/app.jpg)](https://vladlox-creator.github.io/business-finder/demo/)

Built by Vladislav with AI assistance.

## Two ways to use it

It is one program, and both ways do the same search:

| | Good for | Start |
|---|---|---|
| **App in the browser** | Looking at the businesses on a list and a map, and keeping notes about them | `python app.py` |
| **Commands** | Getting an Excel file, a CSV and a report page. [All options and examples](https://github.com/vladlox-creator/business-finder/blob/main/docs/command-line.md) | `python finder.py Berlin dentist` |

## What it does

- **It works for any city,** and for several at once. There are 29 kinds of business, from bakery to vet, and you can add others. The data comes from OpenStreetMap, the free map that anyone can edit. A second open source fills the gaps
- **It checks your own list too.** Choose a CSV or Excel file that you already have, and the app checks its websites, phones and emails in the same way
- **It checks each row.** It opens the website of the business and compares the phone, address and email. Next to each one you see "confirmed on the website", "different on the website" or "not checked"
- **It finds missing emails and phones.** For dentists in Berlin, the list went from 141 emails to 356, and got 62 more phone numbers
- **It looks for websites that are not on the map.** It tries likely names, and takes a website only if it shows the phone or address of the business
- **It helps if something is missing.** Without an email, you get a link to the contact form of the website. Without an address, you see the nearest one on the map, marked as "near"
- **It finds the Facebook and Instagram pages.** For some cafes they are the only way to write. The pages themselves are not opened
- **It tells you how long it takes.** During a search, you see about how many minutes are left. A city with 200 businesses takes about 5 minutes the first time
- **It saves businesses, not people.** `info@` is saved, `anna.schmidt@` never is
- **It checks the websites too.** Does the website still exist, does it open without a warning, and is it more than a page like "This domain is for sale"? Is there a version for phones, a secure connection, a way to write or call? You see every problem with an explanation. It says "no problem found" and not "good", because it doesn't look at speed or design
- **It gives every website a grade** from A to F, and says what to fix first. It also shows what a website is built with, for example an old WordPress, and compares it with the others in the list
- **It shows who to contact first.** "Ready to contact" has the businesses with a reason and a phone or email. The most common reason is that the map has no website, so there is a button to search the web first. If you find one, paste it and the app checks it at once. Chains are skipped, because a branch doesn't buy a website
- **It says how sure it is that a business is open,** and why: "confirmed open", "probably open" or "not sure". It also looks for the business in official registers: food in the UK, Denmark, Norway and New York City, and nearly every kind in France. Real businesses that the map misses are added from there. "Not sure" has its own tab and is never "ready to contact"
- **It shows what changed.** Search a city again after a month: you see who is new, whose website stopped working or came back, and who may be closed now
- **It warns about old entries.** You see "possibly closed" if the website is gone, and "Closed now" if the map says so. If there is no email, the list says why

## Run it

**On Windows,** download [BusinessFinder-Setup.exe](https://github.com/vladlox-creator/business-finder/releases/latest) from the newest release (under "Assets") and open it. You need nothing else. It is not signed, because a certificate costs money every year, so Windows warns you the first time: click "More info" and "Run anyway". GitHub [builds and tests the file](https://github.com/vladlox-creator/business-finder/actions/workflows/windows.yml) from the code that you see here.

**On Mac and Linux,** or for the commands:

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer.
2. Open **PowerShell** on Windows (press the Windows key and type its name), or the **Terminal** on Mac and Linux.
3. Type these commands there. On Mac and Linux, write `python3` instead of `python`:

| What you want | Command |
|---|---|
| Install it | `python -m pip install business-finder` |
| Put the icon on the desktop, only on Windows | `python -m business_finder.desktop --shortcut` |
| Start the app without the icon | `python -m business_finder.desktop` |
| Save an Excel file without the app | `python -m business_finder.finder "Graz, Austria" restaurant` |
| Get the newest version | `python -m pip install --upgrade business-finder` |
| Remove it | `python -m pip uninstall business-finder` |

If Linux says "externally-managed-environment", use `pipx install business-finder`, and start the app with `business-finder-app`.

The app opens in its own window, and on Linux in your browser. Your lists are in the folder `Business Finder` in your home folder: copy the file `app.db` there to keep a backup. They stay when you update or remove the program.

Or run the newest code:

```
git clone https://github.com/vladlox-creator/business-finder.git
cd business-finder
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS and Linux
python -m pip install -r requirements.txt

python app.py                   # then open http://127.0.0.1:5000
```

- **Find:** follow the progress, start with the businesses that are ready to contact, change their status in the list, see them on a map and download it as Excel
- **My list:** each business has a page for your status, notes and the date of the next contact
- **Work:** links to your freelance projects. If [Job Scraper](https://github.com/vladlox-creator/job-scraper) is in the folder next to this one, you see its open jobs there too

The app runs only on your computer. If you start it with `python app.py`, your lists are in the folder where you are. To use it on a web server, read the first lines of `business_finder/app.py`: it needs a password in front of it.

Tests need no internet: `python -m pip install -r requirements-dev.txt`, then `python -m pytest`.

## How accurate is it?

I tested it with places that I had not used while building it, and opened the websites in a real browser:

| | Result |
|---|---|
| Phones and addresses marked "confirmed" that are really on the website | 143 of 143 |
| Websites called gone, broken or in need of work, and it was right | 29 of 31 |
| Emails in the list that look like a person's | 0 of 46 |
| Businesses "confirmed open" by their own website that are in the official UK food register | 92% of 196 |
| Businesses with a phone, an email or a website, in eight cities | 71% of 1,036 |
| An email, if the website can be read | 77% of 422 |
| Businesses with a page on Facebook or Instagram, in the same cities | 52% |

It prefers a missing email to a wrong one. [All tests and mistakes](https://github.com/vladlox-creator/business-finder/blob/main/docs/accuracy.md)

## Limits

- **It knows only what is in the open data.** In some cities and kinds of business, many are missing
- **"No website on the map" is no proof.** Search the web for the name before you contact a business
- **"Probably open" is no promise.** Maps are never complete or quite up to date, and no list knows who closed yesterday. Only the UK, France, Denmark, Norway and New York City have an official list in the app
- **Some websites can't be checked,** because they are slow, don't let programs in, or build their text in the browser. The list says "could not check"
- **It finds more emails in some languages:** English, German, French, Spanish, Portuguese, Italian, Dutch and Polish
- **A public address is not a permission to send advertising.** Check the rules of your country first, for example GDPR and the German UWG

[More limits](https://github.com/vladlox-creator/business-finder/blob/main/docs/accuracy.md#more-limits) · [How the code works](https://github.com/vladlox-creator/business-finder/blob/main/CONTRIBUTING.md#where-is-what)

## Data

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [Open Database License](https://opendatacommons.org/licenses/odbl/). If you publish a list made with this program, keep this credit and share the list under the same license. The list also has data from [Overture Maps](https://docs.overturemaps.org/attribution/) (Meta, Microsoft, Foursquare and others, under CDLA-Permissive-2.0, Apache-2.0 or CC0). Each row names its source and license.

The official registers, which say if a business is open:

- UK: contains public sector information from the [Food Standards Agency](https://ratings.food.gov.uk/open-data), licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)
- France: [Sirene](https://recherche-entreprises.api.gouv.fr) from INSEE, under the Licence Ouverte 2.0
- Denmark: [findsmiley.dk](https://www.findsmiley.dk) from Fødevarestyrelsen. Companies that want no advertising are never "ready to contact"
- Norway: [Smilefjes](https://smilefjes.mattilsynet.no) from Mattilsynet, under an open license
- New York: [restaurant inspections](https://data.cityofnewyork.us/d/43nn-pn8j) from the Department of Health and Mental Hygiene, NYC Open Data

The searches use the public [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) services, which are for moderate use. You can also [use other servers](https://github.com/vladlox-creator/business-finder/blob/main/docs/command-line.md#other-servers).

[MIT license](https://github.com/vladlox-creator/business-finder/blob/main/LICENSE) for the code. The map in the app is made with [Leaflet](https://leafletjs.com) (BSD-2-Clause, in `static/leaflet`), the font is [Overpass](https://github.com/RedHatOfficial/Overpass) (SIL Open Font License, in `static/fonts`) and the icons are from [Lucide](https://lucide.dev) (ISC, in `static/icons.svg`).
