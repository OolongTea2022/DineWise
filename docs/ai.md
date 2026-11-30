# AI features

[← Back to the README](../README.md)

Both AI features need a login. All Claude API calls go through
`backend/app/services/ai_client.py`.

## Settings (`backend/.env`)

- `AI_MODE=mock` (default): simple word rules and fixed sentences, no AI calls, no cost.
  Use this for daily work.
- `AI_MODE=live`: real Claude calls with `ANTHROPIC_API_KEY`.
- `AI_MODE=off`: the AI pages say AI is turned off.

Limits: `AI_USER_DAILY_LIMIT` (30 questions per user per day), `AI_MONTHLY_LIMIT` (3000
Claude calls per month for the whole site), `AI_DEEP_DIVE_DAILY_LIMIT` (10 deep dives per
user per day) and `AI_WEB_SEARCH_MONTHLY_LIMIT` (500 web searches per month). If Claude
fails or a limit is reached, Ask DineWise still answers with the simple rules.

## Ask DineWise (`/ask`)

Code: `services/ai_search.py`. One question works like this:

1. **Understand**: Claude turns the message into filters (cuisine, price, rating, walking
   time, diet and other features, open now). It must answer with a fixed tool format, and
   it starts from the last filters, so follow-ups like "cheaper" work.
2. **Search**: our own code finds and ranks matching places in the database, with real
   walking times. If too few match, it relaxes some limits and says which ones. No AI here.
3. **Pick**: Claude picks the best 3 to 5 of those real places and writes one reason for
   each. The server checks every place id. Review quotes are copied from our database by
   id, never written by the AI.

The answer is sent step by step (Server-Sent Events), so the page shows the filters, then
dots on the map, then the cards. About 4 seconds and $0.002 per question.

**Saved conversations.** Each answer is saved in the `ai_conversations` table (the newest
30 per user). The page reopens your last one, and `?c=<id>` in the address opens a given one.

**Walking routes.** Real routes on streets come from the free OSRM foot router
(`services/walking.py`, OpenStreetMap data, no key). Routes from NYU Tandon to all 523
places are saved in `backend/data/walk_routes.json`, so the usual case needs no internet.
Make it again with `python -m app.services.walking` (about 10 minutes, one request per
second). From another start point we ask the router live for the candidates only; if it
does not answer, the page shows an estimate and says so. Address search uses
OpenStreetMap's Nominatim (`services/geocoding.py`, at most one request per second, New
York City only). "Open now" and "open when you arrive" use OpenStreetMap opening hours
(`services/opening_hours.py`).

## Deep dive

Code: `services/deep_dive.py`. This is a small agent:

1. Claude decides by itself what to search for and how many times (Anthropic's web search
   tool, at most `AI_DEEP_DIVE_MAX_SEARCHES`).
2. It writes the report with our `write_report` tool: "At a glance" (warnings, dishes to
   try, who it suits, the overall tone, prices seen online) and short points with key words
   marked.
3. Our code keeps only points whose source URL really came back from those searches, and
   numbers the sources so every point links to its page.

The research runs as a background job on the server, so closing the panel does not lose it
(and does not cost a second deep dive). Reports are saved and free to open again; after
`AI_DEEP_DIVE_CACHE_DAYS` (7) they are marked "may be out of date" and the user can search
again. **My account → My deep dives** lists the reports a user opened. One deep dive costs
about $0.03 to $0.06 and takes 15 to 25 seconds. In mock mode it shows a demo report from
our own data.
