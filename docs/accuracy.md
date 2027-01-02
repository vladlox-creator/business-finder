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
| No way to write, call or book | 5 | 5, but see below |
| No description for search engines | 35 | 33 |
| No useful title | 2 | 1 |

The browser found no phone problem that the program had missed. The first try was worse: it did not know that `initial-scale=1` is enough for a phone, and it did not look for a secure version of a website. Both are corrected, and the numbers are from after that.

**Correction, 31 December 2026:** "No way to write, call or book" was not reliable. I looked again at the businesses in Bristol with this mark. One website builds its contact form with a script, so the program saw no form. Others had pages that the program never opened. Now it says this only if it read every page of the website, and no page has a place for a form. In the four cities below, no website has this mark anymore.

- Bad websites are rare here. Closed addresses and businesses with only a Facebook page were more common
- "No website known" means only that the map has no link. That was 838 of 1,018 businesses, and many of them surely have a website
- The checks say nothing about how a website looks

## Is a "ready to contact" business a good lead?

On 31 December 2026, I tried the new groups on two places that I had not used for the rules: cafes in Norwich and hotels in Graz. For all 25 businesses that were "ready to contact", I searched the web for the name and street, with AI assistance. For the closed addresses I also asked a second name server.

| Reason | Leads | The reason is right | What was wrong |
|---|---|---|---|
| Website is gone | 7 | 5 | All 7 addresses are really gone. But one business has a new website, and one is closed |
| Only social media | 6 | 5 | One has a website that is not on the map |
| No website on the map | 12 | 7 | Two have a website, and three belong to a bigger company |
| Together | 25 | 17 | |

"Right" for the last two reasons means that I found no website. A search can miss one. So look for the name before you write to a business, above all if the reason is "No website on the map".

How much Overture Maps fills in, without adding a business:

| | Businesses | Websites filled in | Phones filled in | Extra time |
|---|---|---|---|---|
| Cafes in Norwich | 168 | 17 | 28 | 21 seconds |
| Hotels in Graz | 84 | 2 | 3 | 20 seconds |
| Cafes in Bristol | 447 | 54 | 93 | 17 seconds |
| Hotels in Salzburg | 142 | 10 | 20 | 14 seconds |

The map says "Stein" and Overture says "Hotel Stein". Since 31 December 2026 these become one business too, if they are next to each other and have no different phone or website. In 12 saved searches with 2,174 businesses, this found 77 more websites and 116 more phone numbers. I read two random samples of 40 joined pairs. One pair was wrong, a hotel and the restaurant in the same house, so now these two stay apart.

I found this gap when I compared my hotels in Salzburg with the results of [WebsiteFinder](https://codeberg.org/hjacobs/osm-websitefinder) by Henning Jacobs.

The mapper 9_tab wrote [how they updated the hotels in Geneva](https://www.openstreetmap.org/user/9_tab/diary/407956), and which details they added to the map. I tried these details on 31 December 2026:

- **Closed for now** (`disused=yes`): such a hotel is not a lead anymore
- **Brands** (`brand`): a hotel with a brand that is not its own name belongs to a group. In Geneva, Salzburg, York and Lisbon, 838 hotels, 16 are not offered as leads anymore because of these two details
- **Old names** (`old_name`): I don't use them. They matched one more hotel in Geneva, and its website was from before the hotel changed its name

## Six new cities

On 31 December 2026, I searched six places that I had never used before: hotels in Innsbruck, restaurants in Tartu and Galway, cafes in Utrecht, dentists in Verona and florists in Leipzig. Together 517 businesses. The app said about 31 of the possible contacts that their website is gone, broken, only a placeholder or needs work. I opened every website in a browser with the size of a phone, and asked two name servers about the ones that are gone.

- **29 of 31 were right**
- One website had a big button "Order online", but the app said that there is no way to order. This is corrected
- One hotel shows a small page to choose the language first. Only this page has no version for phones, the pages behind it have one. The app still gets this wrong

In nine other cities I looked at the websites that only Overture knows and that don't work anymore. Some belonged to somebody else, for example to a band with nearly the same name as a restaurant. Now such a website only counts if its address has the name of the business. Without it, the list says "No website on the map". This changed 9 of 2,184 businesses.

## How complete is the list?

On 1 January 2027, I looked for the reasons why details are missing, and changed four things:

- **Overture Maps fills more gaps.** The same business can have another category there, for example our cafe is their bakery. Now that doesn't matter, if the name and the place are the same. To fill a gap, a less certain entry is enough too. To add a new business, it still isn't
- **The app tries likely website names.** For the cafe Viet Cyclo it tries vietcyclo.co.uk. Such a website only counts if it shows the phone number or the address of the business
- **More business emails are recognized,** for example a Gmail address with the name of the business and the city
- **Opening hours** and phone numbers in the text of a website fill empty cells. Opening hours that look like the unchanged default of a website builder don't count

Then I compared the version before with the new one in eight cities that I had never used. These are 1,003 businesses on the map, without adding others:

| | Website | Phone | Email | Address | Opening hours |
|---|---|---|---|---|---|
| Hotels in Dresden (228) | 77% → 87% | 80% → 89% | 48% → 57% | 93% → 96% | 12% → 13% |
| Dentists in Porto (39) | 44% → 67% | 46% → 72% | 28% → 44% | 59% → 79% | 36% → 41% |
| Cafes in Nottingham (259) | 28% → 41% | 28% → 48% | 11% → 19% | 93% → 94% | 18% → 19% |
| Hairdressers in Limerick (82) | 17% → 21% | 39% → 56% | 6% → 10% | 49% → 61% | 13% → 18% |
| Restaurants in Maribor (135) | 57% → 62% | 68% → 78% | 33% → 39% | 84% → 87% | 62% → 63% |
| Cafes in Cluj-Napoca (159) | 23% → 36% | 31% → 54% | 16% → 27% | 54% → 69% | 43% → 43% |
| Florists in Haarlem (22) | 41% → 59% | 23% → 68% | 23% → 50% | 82% → 86% | 27% → 32% |
| Bakeries in Linz (79) | 59% → 70% | 56% → 72% | 44% → 58% | 57% → 73% | 86% → 86% |
| **All** | **45% → 55%** | **49% → 66%** | **27% → 36%** | **77% → 85%** | **32% → 34%** |

Links to social networks and directories don't count as a website here. Businesses without any phone, email or website went from 446 to 293.

- I read 80 random pairs that were joined, from the 16 searches that I used to build this. All were the same business
- I read all new emails in the eight cities. One looked like a person's, so I made the rule stricter and searched all cities again
- I corrected two more mistakes that I saw there: default opening hours, and booking pages that counted as websites. So the numbers are not completely independent of these cities
- I did not open these websites in a browser

**Why not 100%?** I took 16 random businesses that still had no website, and searched the web for each, with AI assistance. I found no website of their own for any of them: only directories, delivery services and booking pages, or nothing at all. 16 is a small sample, and a search can miss one. But most of the missing websites probably don't exist.

**Version 1.3** was measured in the same eight cities on 2 January 2027. With the businesses that are added from the UK register, these are 1,035:

| Website | Phone | Email | Address | Opening hours | Any contact | Facebook or Instagram |
|---|---|---|---|---|---|---|
| 55% | 67% | 35% | 85% | 33% | 71% | 52% |

If I leave out the ones marked "not sure", 688 are left. Of these, 73% have a website, 86% a phone, 47% an email and 90% any contact.

**More emails after version 1.3.** 57 of these websites show an email, but the program took it for the address of a person. I read all 57. Now it knows 3,394 first names from Wikidata, so `robert@` stays out, and `food@` or an address with the name of the website is taken. That brought 24 more.

The eight cities after this, with 1,036 businesses:

| Website | Phone | Email | Email, if the website can be read | Any contact | "Not sure" if open |
|---|---|---|---|---|---|
| 55% | 67% | 38%, before 35% | 77% of 422 | 71% | 28%, before 34% |

In seven cities in other countries that I had not used for this, 362 websites could be read. They went from 199 emails to 214. I read the 15 new ones, and none was a person's.

**How long it takes.** The eight searches took between 65 and 271 seconds. The app uses these times to say how long a search still takes. I tested that in two other cities: for 235 seconds in Bath it said 231 at the beginning, and for 75 in Coimbra it said 100. On a slower connection it takes longer, and the app notices that while it runs.

## The nearest address and the contact form

Later on 1 January 2027, I added two details for gaps that nothing else fills. The same eight cities, 1,003 businesses:

| | Before | With the new detail |
|---|---|---|
| A real address, or else the nearest one on the map | 85% | 96% |
| An email, or else a contact form | 36% | 38% |

**The nearest address is only a hint where to look.** I tested it with businesses that have an address on the map: I hid it, and looked for the nearest one.

| The business is | Tested | The street is right | The house number is right too |
|---|---|---|---|
| inside a building with an address | 137 | 85% | 71% |
| next to one, up to 25 meters away | 230 | 85% | 25% |

So it has its own column and never counts as the address. The app writes "near Theodorstraße 2". Don't send a letter there without checking.

**The contact form** is only shown if the website has no email, and if the form on the page has a field for a message. A newsletter, a comment or a search doesn't count. Of 111 websites without an email, 25 had one. Forms that a script adds later are missing, because the program can't see them.

## Is the business still open?

On 1 January 2027, I compared the lists with the [official register of food businesses in the UK](https://ratings.food.gov.uk/open-data). Every cafe and restaurant must be in it. First I looked at cafes in two cities:

| In the register | Nottingham | Bristol |
|---|---|---|
| Cafes on OpenStreetMap | 64% | 68% |
| Cafes that only Overture Maps has | 22% | 27% |

Often the register has another business at the address of the missing one. So the app doesn't offer to add the businesses from Overture anymore. In the UK, it adds only those that are in the register too. The command line still has `--overture`.

Then I made rules for "confirmed open", "probably open" and "not sure", and tested them in three cities that I had never used: cafes in Sheffield, restaurants in Cardiff and bars in Exeter. Here the rules did not use the register:

| The sign | Businesses | In the register |
|---|---|---|
| Its own website shows the same address: "confirmed open" | 196 | 92% |
| Two map sources know it: "probably open" | 303 | 71% |
| Its own website shows the same phone: "probably open" | 82 | 70% |
| Only one map source knows it: "not sure" | 257 | 49% |

- Later I found a better sign for the last line. If the one map has a phone, a website or a social page, and somebody edited it in the last three years, 77% of 125 were in the register in five cities. I checked it in four others (Bath, Norwich, Plymouth and Dundee): 78% of 74. So these are "probably open" now. Without contact details it is only 45% of 409
- The first version called the same phone "confirmed" too. This test showed that it is not enough, so I changed it. I also compare the names better now if the address is the same. So the numbers are not completely independent of these cities
- Some businesses are in the register under another name, or without a position. So the real numbers are a bit higher
- For food in the UK, the register itself decides: what is in it is "confirmed open". If it has another business at the address, the app says "not sure", even if the old website still works
- At one address, a new business can have a word in common with the old one. Version 1.2 took Spice Hub for Banophool Spice. In seven cities, 31 of 2,454 confirmations were only based on such a word. By their names, about 25 of them were wrong, so version 1.2.1 doesn't count words like spice or burger alone
- I only tested food businesses in the UK. Other kinds and countries can be different
- If the French register says that a business closed, it only counts if nobody changed it on the map after that. A new owner gets a new number
- A place that the map calls former, like `disused:tourism=hotel`, is never added from another source. The mapper 9_tab told me about this tag

### France, Denmark and Norway

On 2 January 2027, I added three more registers. First I checked if they show the same as the one in the UK:

| In the register | Two maps know it | Only one map | Only Overture Maps |
|---|---|---|---|
| Restaurants in Nantes | 74% | 39% | 32% |
| Hairdressers in Nantes | 65% | 41% | 17% |
| Dentists in Nantes | 77% | 25% | 36% |
| Restaurants in Aarhus | 70% | 9% | 41% |
| Cafes in Aarhus | 79% | 5% | 29% |
| Restaurants in Bergen | 70% | 15% | 37% |

They do. But a business that is missing there is not always closed: in France, many shops are only known by the name of the company, and the lists of Denmark and Norway have no positions. So outside the UK, these registers only prove that a business is open. I don't read the names of people who own a French business alone, so some are not found.

Then I searched other cities. The websites were not read for this:

| | On the map | In the register | Added from the register |
|---|---|---|---|
| Restaurants in Toulouse | 871 | 526 | 314 |
| Bakeries in Dijon | 98 | 45 | 13 |
| Florists in Lille | 25 | 14 | 3 |
| Restaurants in Odense | 102 | 69 | 138 |
| Bars in Aalborg | 89 | 46 | 14 |
| Restaurants in Trondheim | 171 | 79 | 44 |
| Cafes in Stavanger | 44 | 17 | 3 |

I read 5 of the added ones in each city or fewer, 31 together. All looked like real businesses of this kind, but I did not check them anywhere else. I found no free list of shops for Germany, Austria, the Netherlands, Belgium, Ireland, Italy or Portugal.

### New York City

On 2 January 2027, I added the list of restaurants, cafes and bars that are active in New York City:

| | In the register | Two maps know it | Only one map | Added from the register |
|---|---|---|---|---|
| Restaurants in Staten Island | 338 of 455 | 79% | 61% | 239 |
| Cafes in Brooklyn | 634 of 834 | 81% | 56% | 399 |
| Bars in Manhattan | 683 of 903 | 79% | 62% | 532 |

- It only proves that a business is open. Many that are missing there have another name, for example that of the company
- It also has phone numbers, but the app doesn't use them. Only 58% of 811 were the same as on the map. On 29 websites that show a number, 10 had another one. Such a number can be a private one
- Bakeries are in the list of another office, so they are not checked

## More limits

- The French register answers slowly. Restaurants in Toulouse take a minute, but in Paris about ten. The answer is saved for a week
- Very big searches can be too much for the free map service. Then it says so, and you can search one district
- If a practice is named after its owner, its public address can contain that name
- "Different on the website" can also mean that a street is written in another way. Look at those rows yourself
- It doesn't use Google Maps, LinkedIn or directories, because their rules don't allow it. It also doesn't decode addresses that a website hides from programs
