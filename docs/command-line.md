# Business Finder: the commands

[Back to the README](../README.md), which also says how to install it.

`finder.py` saves a list as an Excel file, a CSV and a web page with search: [example report](https://vladlox-creator.github.io/business-finder/) · [Excel sample](example/bristol-cafe.xlsx) · [CSV sample](example/bristol-cafe.csv)

[![The report: 47 invented cafes, how many have a phone, a website and an email, and which to contact first](report.jpg)](https://vladlox-creator.github.io/business-finder/)

## Options

If you installed the program with `pip`, type `business-finder` instead of `python finder.py`.

```
python finder.py Berlin dentist
python finder.py "Bristol, UK" cafe          # add the country if there are several
python finder.py "Leeds, UK; York, UK" cafe   # several cities in one file
python finder.py Nairobi hotel --overture    # add the businesses that only the second source has (many are closed)
python finder.py Berlin dentist --with-email     # only businesses with an email
python finder.py Leeds "car repair" --limit 20   # a quick try
python finder.py Vienna --tag shop=pet       # any other kind from the map
python finder.py Berlin dentist --no-websites    # only what is on the map
python finder.py Berlin dentist --json       # also a JSON file, for other programs
```

## Your own list

```
python finder.py --list clients.xlsx
```

It reads a CSV or Excel file with up to 5,000 businesses. The first row has the names of the columns, and their order doesn't matter. Only the name is needed:

| Column | What it is good for |
|---|---|
| Name | Needed |
| Website | The app opens it and looks for problems, an email and the opening hours |
| Phone, address, postcode, city | The app compares them with the website. With one of them and the country, it also looks for websites that are missing |
| Country | A name or two letters: Austria or at |
| Email | An address of a person, like `anna.schmidt@`, is left out, as everywhere in this program |

Columns in German, French, Spanish, Italian and some other languages work too. A list has no positions, so there is no map, and the official registers are not used.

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

Dentists, 29 December 2026, only what is on the maps, before the second source filled any gaps. "Both" means with `--overture`:

| City | Businesses: map / both | With a phone: map / both | With a website: map / both |
|---|---|---|---|
| Berlin | 841 / 2,553 | 60% / 89% | 57% / 70% |
| New York | 602 / 4,122 | 64% / 93% | 38% / 73% |
| São Paulo | 137 / 6,614 | 28% / 95% | 8% / 45% |
| Tokyo | 2,641 / 8,329 | 14% / 79% | 6% / 54% |
| Belgrade | 128 / 559 | 52% / 87% | 26% / 54% |
| Nairobi | 25 / 181 | 8% / 86% | 12% / 53% |

In a small test with 40 businesses per city, both sources and the websites together gave an email for 65% in Nairobi, 42% in Belgrade and New York, 32% in Berlin, 28% in São Paulo and only 10% in Tokyo.

More is not always better: many entries that only Overture has are closed, so they are marked "not sure". For a short, clean list, leave `--overture` out. Then Overture only fills empty cells, and adds no businesses.

## Other servers

The searches use the public [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) services, which are for moderate use. To use other servers, set their addresses before you start the program:

```
$env:NOMINATIM_URL = "https://nominatim.example.com"                  # Windows PowerShell
$env:OVERPASS_URL = "https://overpass.example.com/api/interpreter"
export NOMINATIM_URL=https://nominatim.example.com                    # macOS and Linux
export OVERPASS_URL=https://overpass.example.com/api/interpreter
```
