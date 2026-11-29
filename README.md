# DineWise

DineWise is a website to **search, compare, and review restaurants** near NYU Tandon
(Downtown Brooklyn). Project by Team Five Guys for the NYU Tandon LeetCode Bootcamp (Fall 2026).

Design (Figma): https://www.figma.com/design/M8YoDcJwwSCr9QG5kgsGhe/DineWise?node-id=0-1&t=xR7gSzFbOstPxEDf-1

## What you can do

- **Search and filter**: search by name or cuisine, filter by cuisine, rating and price, sort
  by rating, price or distance.
- **Store locator** (`discover` page): pick a starting point and a distance, and see the
  places on a map, closest first.
- **Compare**: press "Compare" on two restaurants and see rating, price, number of reviews
  and distance side by side.
- **Restaurant page**: photos, address, phone, NYC health grade, map and reviews.
- **Accounts**: sign up / log in, write reviews, save places to your collection.
- **Price per person**: a review can say what you paid per person. The restaurant's price
  ("$" to "$$$$") then comes from the median of those numbers.
- **Events and deals**: restaurant pages show events and deals. The bell in the header tells
  you about new ones at places you saved or reviewed. (We have no real offers, so these are
  sample data, and the website says so.)
- **Reserve a table**: pick a date, time and number of people. The request is saved in
  DineWise only; the restaurant does not get it, and the page says so.
- **My account**: your reservations (cancel them), your reviews (edit or delete them), and
  the events and deals at your places.
- **Ask DineWise (AI, needs login)**: write what you want in your own words ("4 of us, one is
  vegetarian, under $20, 10 minutes away"). The answer shows up step by step: the filters the AI
  understood (as chips you can remove), the places on a map, and cards with a reason, a real
  review quote, walking time, "open now" and deals. You can keep refining ("cheaper", "closer",
  "keep the second one for later"). Details below.

## Where the data comes from

The Yelp API key is not ready yet, so we use real data from
[NYC Open Data](https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j):
523 real restaurants within 1.3 km of NYU Tandon, with real names, addresses, phone
numbers, cuisines, map locations and health grades.

Opening hours, websites and features (vegetarian, outdoor seating, Wi-Fi, ...) come from
[OpenStreetMap](https://www.openstreetmap.org/copyright) for the places it knows
(about two thirds of them). © OpenStreetMap contributors.

That dataset has no prices, ratings, reviews or photos, so for now:

- the sample reviews (and so the star ratings) are **demo data**. About 6 in 10 sample
  reviews also give a demo "price per person",
- a restaurant's price comes from the median "price per person" of its reviews
  (up to $15 = $, $16-30 = $$, $31-60 = $$$, more = $$$$). If no review gave a price, it is
  a guess from the cuisine, and the page says so,
- photos are free **Unsplash** stock photos that match the cuisine (not the real place),
  unless Google's real photos are shown (see below).

The website says this in the footer and on each restaurant page.

**Live Google data.** 494 restaurants have a Google Place ID. When you open a restaurant
page, the backend asks Google for its real rating, reviews, hours and up to 3 photos:

- the real photos replace the stock photos at the top of the page (each one credits its
  author and links to Google Maps),
- the Google rating shows under the restaurant name,
- the "Reviews" section has two tabs: **DineWise** (our reviews, you can write one) and
  **Google** (up to 5 reviews from Google, in their own box).

Set `GOOGLE_PLACES_MODE` in `backend/.env`:

- `mock` (default): fake Google data, no calls, no cost. Use this for daily work.
- `live`: real calls (needs `GOOGLE_PLACES_API_KEY`). One page view = 1 details call + up to
  3 photo calls. Our code stops at 600 details and 900 photo calls per month, below Google's
  free 1,000 each, so it never costs money. When photo calls run out, the page shows stock
  photos again.
- `off`: hide all Google data.

See how many calls are used this month: http://localhost:8000/api/google/usage
(the count starts again on the 1st of each month, Pacific time).

**Cache.** With `GOOGLE_CACHE_ENABLED=true` (the default), the backend saves Google's answer
and downloads its photos for `GOOGLE_CACHE_HOURS` (24). Opening the same restaurant again in
that time makes no Google calls; the page says "Saved ... ago". Photos are saved in
`backend/cache/google_photos/` (ignored by git) and served at `/api/google/photos/...`.
Google's terms only allow saving Place IDs, so this cache is for our class project only:
set `GOOGLE_CACHE_ENABLED=false` to fetch everything live each time, and run
`python -m app.scripts.clear_google_cache` (inside `backend/`) to delete what was saved.

## Quick start (Windows)

You need: **Python 3.11+**, **Node.js 18+** and **Docker Desktop** (running).

Double-click **`start-dev.bat`** in this folder (or run it in a terminal). It will:

1. install the Python packages (in `backend/.venv`),
2. start the Postgres database with Docker,
3. create the tables and load the restaurants,
4. install the frontend packages,
5. open two windows (API and website) and open http://localhost:5173 in your browser.

Demo account: **demo@dinewise.app / dinewise123**

If something fails, read `.dev-logs/setup.log`.

On Mac / Linux, or to do it step by step, see [backend/README.md](backend/README.md) and
[frontend/README.md](frontend/README.md).

## Project layout

```
backend/    FastAPI + SQLAlchemy + PostgreSQL (the API)
frontend/   React + Vite (the website)
start-dev.bat   one-click setup and start (Windows)
AGENTS.md   rules for AI coding tools and for us
```

## AI search (Ask DineWise)

The page is `/ask` (also linked from the home page and the user menu). One question works like this:

1. **Understand**: Claude turns the message into filters (cuisine, price, rating, walking time,
   diet and other features, open now). It starts from the last filters, so follow-ups work.
2. **Search**: our own code finds and ranks matching places in the database. If too few match, it
   relaxes some limits and says which ones.
3. **Pick**: Claude picks the best 3 to 5 of those real places and writes one reason for each.
   Review quotes are copied from our database by id, never written by the AI.

Claude only sees our own data (never Google's data) and can only pick places we gave it.
"Open now" uses OpenStreetMap opening hours (`services/opening_hours.py`).

Settings in `backend/.env`:

- `AI_MODE=mock` (default): simple word rules and fixed sentences, no AI calls, no cost.
- `AI_MODE=live`: real Claude calls with `ANTHROPIC_API_KEY`. About $0.002 per question.
- `AI_MODE=off`: the AI page says AI is turned off.
- `AI_USER_DAILY_LIMIT` (30 questions per user per day) and `AI_MONTHLY_LIMIT` (3000 Claude calls
  per month for the whole site). If Claude fails or a limit is reached, the page still answers
  with the simple rules.
