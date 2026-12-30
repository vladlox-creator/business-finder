# How the results were checked

On 29 December 2026, I took two random samples from places that were not used while building the program: 100 restaurants in Lyon (with its 58 towns, because the search area was bigger then) and 100 hairdressers in Melbourne. In each city, 50 come from OpenStreetMap and 50 only from Overture Maps (`--overture`). All of them have a website. With AI assistance, I opened the websites in a real browser and compared them with the list.

The city, the kind and the random rows were fixed before I saw any result. Lyon showed mistakes, so I fixed the general causes and measured again in Melbourne. The Lyon numbers are from **before** those fixes. The rules did not change again before these numbers were counted.

## Can you trust the marks?

| Mark in the list | Lyon | Melbourne |
|---|---|---|
| Phone "confirmed on the website", seen there in the browser too | 46 of 46 | 34 of 34 |
| Address "confirmed on the website", seen there in the browser too | 37 of 37 | 26 of 26 |
| "The website no longer exists", the browser agrees | 17 of 17 | 16 of 16 |
| Phone "different on the website", the website really shows another one | 4 of 4 | 6 of 6 |
| Address "different on the website", it really is another one | 1 of 3 | 2 of 4 |

So "confirmed" is reliable. "Different" for an address means "look at it yourself": sometimes it is the same place, written in another way. Three confirmed and four different details are not in the table, because the browser did not show them.

## Emails

| | Lyon | Melbourne |
|---|---|---|
| Emails in the list | 26 | 20 |
| The website shows the same one | 13 | 13 |
| Only on the map, or the website did not open | 13 | 7 |
| Addresses that look like a person's or a web agency's | 0 | 0 |
| Business emails on the websites that the program found | 13 of 31 | 13 of 23 |

It is careful, so it misses some. The usual reasons: the address appears only in a browser, or it is a Gmail address that could belong to a person.

## How old is the data?

- **From OpenStreetMap,** 10 of 100 websites no longer exist
- **Only from Overture,** 23 of 100 no longer exist. That's why this source is optional, and why such rows say "possibly closed"
- A higher limit for Overture's confidence value does not help. For dentists and cafes in Berlin, 24% of the websites were gone at a value of 0.75, but also 23% at 0.9
- About 4 in 10 rows could not be checked, because the website was gone, empty without a browser, or only a page on Facebook or a booking service. They say "not checked"

## What changed after this check

Later the same day, I added business words in Spanish, Portuguese, Italian, Dutch and Polish, and better rules for short street names. I compared the old and the new version on websites from cities that I had not looked at before: Warsaw, Rotterdam, Rome, Madrid, Porto and Bilbao.

| | Before | After |
|---|---|---|
| Websites with a business email found, of 100 | 40 | 49 |
| Addresses confirmed, of 109 | 47 | 69 |

After that, I added a few words for vets that I saw missing there. With them it is 54 emails, but that number is too optimistic for a new place. I read the changed addresses and found no wrong one, and no email looked like a person's. I did not open these websites in a browser.

## The first check

A day earlier, I compared 50 rows from OpenStreetMap: dentists in Berlin and cafes in Bristol. The program found 25 of 31 business emails there. That was too optimistic, because I built the rules with those two cities in mind. The new samples show what to expect in a new place.

100 rows per city are still a small sample. Another city or kind can be better or worse.

## The website check

On 30 December 2026, the program checked cafes in Bristol, and car repair shops and hairdressers in Leeds. Then a real browser opened the same 123 websites as a phone, and 121 of them loaded:

| Problem | The program says | The browser agrees |
|---|---|---|
| No version for phones | 1 | 1 |
| No way to write, call or book | 5 | 5 |
| No description for search engines | 35 | 33 |
| No useful title | 2 | 1 |

The browser found no phone problem that the program had missed. The first try was worse: it did not know that `initial-scale=1` is enough for a phone, and it did not look for a secure version of a website. Both are corrected, and the numbers are from after that.

- Bad websites are rare here. Closed addresses and businesses with only a Facebook page were more common
- "No website known" means only that the map has no link. That was 838 of 1,018 businesses, and many of them surely have a website
- The checks say nothing about how a website looks
