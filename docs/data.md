# Where the data comes from

[← Back to the README](../README.md)

## Restaurants

The brief asked us to use the Yelp API, but Yelp only gave us its Base plan. So we use
real data from
[NYC Open Data](https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j):
523 real restaurants within 1.3 km of NYU Tandon, with real names, addresses, phone
numbers, cuisines, map locations and health grades.

Opening hours, websites and features (vegetarian, outdoor seating, Wi-Fi, ...) come from
[OpenStreetMap](https://www.openstreetmap.org/copyright) for the places it knows
(about two thirds of them). © OpenStreetMap contributors.

These files are in `backend/data/` and loaded by the seed script.

## What is demo data

The datasets above have no prices, ratings, reviews or photos, so:

- the sample reviews (and so the star ratings) are **demo data**. About 6 in 10 sample
  reviews also give a demo "price per person",
- a restaurant's price comes from the median "price per person" of its reviews
  (up to $15 = $, $16-30 = $$, $31-60 = $$$, more = $$$$). If no review gave a price, the
  level is a guess from the cuisine, and the page marks it "est.",
- events and deals are sample data,
- photos are free **Unsplash** stock photos that match the cuisine (not the real place),
  unless Google's real photos are shown (see below).

The website says this in the footer and on each restaurant page.

## Live Google data

494 restaurants have a Google Place ID. When you open a restaurant page, the backend asks
Google for its real rating, reviews, hours and up to 3 photos:

- the real photos replace the stock photos at the top of the page (each one credits its
  author and links to Google Maps),
- the Google rating shows under the restaurant name,
- the "Reviews" section has two tabs: **DineWise** (our reviews, you can write one) and
  **Google** (up to 5 reviews from Google, in their own box).

Set `GOOGLE_PLACES_MODE` in `backend/.env`:

- `mock` (default): fake Google data, no calls, no cost. Use this for daily work.
- `live`: real calls (needs `GOOGLE_PLACES_API_KEY`). One page view = 1 details call + up to
  3 photo calls. Our code stops at 600 details and 900 photo calls per month, below Google's
  free 1,000 each. When photo calls run out, the page shows stock photos again.
- `off`: hide all Google data.

The monthly count is kept in each computer's own database. If several people use the same
key in `live` mode, lower `GOOGLE_DETAILS_MONTHLY_LIMIT` and `GOOGLE_PHOTOS_MONTHLY_LIMIT`
so the total stays under Google's free calls.

See how many calls are used this month: http://localhost:8000/api/google/usage
(the count starts again on the 1st of each month, Pacific time).

## Google cache

With `GOOGLE_CACHE_ENABLED=true` (the default), the backend saves Google's answer and
downloads its photos for `GOOGLE_CACHE_HOURS` (24). Opening the same restaurant again in
that time makes no Google calls; the page says "Saved ... ago". Photos are saved in
`backend/cache/google_photos/` (ignored by git) and served at `/api/google/photos/...`.

Google's terms only allow saving Place IDs, so this cache is for our class project only:
set `GOOGLE_CACHE_ENABLED=false` to fetch everything live each time, and run
`python -m app.scripts.clear_google_cache` (inside `backend/`) to delete what was saved.

Google data is only shown to users. It is never sent to the AI.
