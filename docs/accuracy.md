# How the results were checked

On 28 December 2026, I took 50 random businesses that have a website: 25 dentists in Berlin and 25 cafes in Bristol. Each row was compared with what the business's own website says, with AI assistance. Pages that show nothing without a browser were opened in one.

| Detail | In the list | The website says the same | Different | Could not be checked |
|---|---|---|---|---|
| Address | 47 | 39 | 1 | 7 |
| Phone | 24 | 20 | 0 | 4 |
| Email | 30 | 25 | 0 | 5 |

"Could not be checked" means that the website is gone, does not allow programs, or does not show this detail. In the email row, these five come from the map: three websites don't show an address openly, and two show another one.

## Emails

- **No personal addresses:** none of the 30 looks like a person's address, and none belongs to the company that made the website
- **Found 25 of 31:** six websites show an address of the business that the program did not take. Four don't look like a business address to it, for example `beacon@` and `jostea@`. One is on another domain, and one appears only in a browser
- **Chains:** 4 of the 30 are the address of the head office, not of the one cafe

## The second source, `--overture`

I also took 48 random dentists that only Overture knows, 12 each in Nairobi, São Paulo, Belgrade and Berlin:

- **27 have a website.** 20 opened, and all 20 belong to the right business. 18 of them show the same phone number
- 3 website addresses no longer exist, and 4 did not let the program in
- **21 have no website,** so they could not be checked this way

So most entries are real, but some are old. That's why this source is optional.

## Other things to know

- 3 of the 50 links on the map were out of date or wrong
- One "cafe" is really a ramen restaurant. The kind of business is what people wrote on the map
- Later the program also learned the tag `shop=coffee`, so the example list for Bristol has 448 cafes, a few more than on the day of the check
- Two postcodes differ in the last letters
- The check found a mistake: `twodaycoffee@gmail.com` was refused. The table shows the result after that fix, so it is a little better than a completely new sample would be

50 rows are a small sample, so another city or kind can be a few percent better or worse. What is on the map also differs a lot: 60% of the dentists in Berlin have a phone number, but only 10% of the cafes in Bristol.
