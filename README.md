<div align="center">

<img src="docs/images/logo.svg" alt="DineWise logo" width="60">

# DineWise

**Search, compare and review places to eat around NYU Tandon, with an AI helper that finds real places for you.**

![React](https://img.shields.io/badge/React_18-20232A?logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-4169E1?logo=postgresql&logoColor=white)
![Leaflet](https://img.shields.io/badge/Leaflet-199900?logo=leaflet&logoColor=white)
![Claude API](https://img.shields.io/badge/Claude_API-D97757?logo=anthropic&logoColor=white)

[Features](#features) · [Quick start](#quick-start) · [AI features](#ai-features) · [How it's built](#how-its-built) · [Team](#team)

<img src="docs/images/ask-demo.gif" alt="Ask DineWise: type a request in plain words, see the filters, numbered places on a map with real walking routes, and cards with reasons" width="880">

<sub>Ask DineWise: one sentence in, real places out, with walking routes and arrival times.</sub>

</div>

## Features

Everything the project brief suggested, plus two AI features.

<table>
  <tr>
    <td width="50%"><img src="docs/images/search.jpg" alt="Home page with search and filters"><br><b>Search and filter</b><br>By name, cuisine, rating, price and distance. Each price button shows the dollar range.</td>
    <td width="50%"><img src="docs/images/store-locator.jpg" alt="Store locator map"><br><b>Store locator</b><br>Pick a starting point and a distance, see the places on a map, closest first.</td>
  </tr>
  <tr>
    <td><img src="docs/images/restaurant.jpg" alt="Restaurant page"><br><b>Restaurant page</b><br>Our reviews and live Google rating, reviews and photos, hours, NYC health grade, and a table request.</td>
    <td><img src="docs/images/compare.jpg" alt="Compare page"><br><b>Compare</b><br>Two places side by side, with a clear pick.</td>
  </tr>
  <tr>
    <td><img src="docs/images/ask-dinewise.jpg" alt="Ask DineWise answer"><br><b>Ask DineWise (AI)</b><br>Ask in your own words. Get cards, real walking routes and the time you would arrive.</td>
    <td><img src="docs/images/deep-dive.jpg" alt="Deep dive report for two places"><br><b>Deep dive (AI agent)</b><br>The AI researches the web and sums up what people say. Every point links to its source.</td>
  </tr>
</table>

Also: **accounts and reviews** (say what you paid per person), a **wishlist** (your
collection), **deal alerts** for places you saved or reviewed, **table requests** you can
track in **My account**, and saved **AI history**.

<p align="center">
  <img src="docs/images/phone-ask.jpg" alt="Ask DineWise on a phone" width="260">
  &nbsp;&nbsp;
  <img src="docs/images/phone-dive.jpg" alt="Deep dive on a phone" width="260">
  <br><sub>Every page works on a phone, down to a 320-pixel screen.</sub>
</p>

## Quick start

You need **Python 3.11+**, **Node.js 18+** and **Docker Desktop** (running).

1. Clone the repo.
2. On Windows, double-click **`start-dev.bat`**. It installs everything, starts the
   database, loads the restaurants, and opens http://localhost:5173.
3. Log in with the demo account **demo@dinewise.app / dinewise123**.

No API keys are needed: by default Google data and the AI run in **mock** mode (fake data,
no cost). To use real Google data or real AI, put the keys in `backend/.env` and set
`GOOGLE_PLACES_MODE=live` or `AI_MODE=live`.

On Mac or Linux, or to do it step by step, see [backend/README.md](backend/README.md) and
[frontend/README.md](frontend/README.md). If something fails, read `.dev-logs/setup.log`.

## AI features

Both need a login, and our own code checks every answer: **the AI never makes up a
restaurant, a review or a source.**

**Ask DineWise** is a three-step pipeline:

```mermaid
flowchart LR
    Q["“Dinner for 4, one is vegetarian,<br>about $20 each, open now”"] --> U["1 · Understand<br>Claude turns words into filters"]
    U --> S["2 · Search<br>our code: database + real walking routes<br>(no AI)"]
    S --> P["3 · Pick<br>Claude picks 3–5 places and says why"]
    P --> C{"Server checks<br>every place and quote"}
    C --> A["Cards + map + arrival times"]
```

**Deep dive** is an agent: Claude decides what to search on the web and how many times,
then writes a report with our tool, and our code removes any point whose link did not come
from those searches.

```mermaid
flowchart LR
    R["Restaurant"] --> C["Claude decides<br>what to search"]
    C -->|"up to 5 times"| W["Web search"]
    W --> C
    C --> T["write_report tool"]
    T --> K{"Our code:<br>is every link from<br>the searches?"}
    K -->|yes| G["“At a glance” + sourced points"]
    K -->|no| X["point removed"]
```

Guardrails: login required, daily limits per user (30 questions, 10 deep dives), a hard
monthly budget, a free mock mode for development, and a rule-based fallback if Claude
fails. Google data is never sent to the AI.
More detail: [docs/ai.md](docs/ai.md).

## How it's built

```mermaid
flowchart LR
    F["React + Vite<br>(desktop and phone)"] --> R
    subgraph B["FastAPI backend"]
        R["routes"] --> SV["services"] --> CR["crud"]
    end
    CR --> DB[("PostgreSQL<br>Alembic migrations")]
    SV --> X["NYC Open Data · OpenStreetMap / OSRM<br>Google Places · Claude API"]
```

| Data | Source |
|---|---|
| 523 restaurants: names, addresses, cuisines, health grades | [NYC Open Data](https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j) |
| Opening hours, websites, features, walking routes | [OpenStreetMap](https://www.openstreetmap.org/copyright) |
| Live rating, reviews and photos | Google Places API (cached for one day) |
| Our reviews, prices paid, saves, table requests | DineWise users (sample reviews and deals are demo data) |

More detail: [docs/data.md](docs/data.md). The API endpoints are listed in
[backend/README.md](backend/README.md).

```
backend/        FastAPI + SQLAlchemy + PostgreSQL (the API)
frontend/       React + Vite (the website)
docs/           more detail on the data and the AI
start-dev.bat   one-click setup and start (Windows)
AGENTS.md       rules for AI coding tools and for us
```

## Team

**Team Five Guys** · NYU Tandon LeetCode Bootcamp, Fall 2026

Boxi Jiang · Linqian Yang · Kaiyue Wang · Liutianjiao Song · Harry Zhang

Design: [Figma](https://www.figma.com/design/M8YoDcJwwSCr9QG5kgsGhe/DineWise?node-id=0-1&t=xR7gSzFbOstPxEDf-1)
