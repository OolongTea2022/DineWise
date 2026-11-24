# DineWise frontend

React 18 + Vite. Plain CSS (no CSS framework), with the colors and fonts from our Figma
design. The map uses Leaflet with OpenStreetMap tiles (free, no key). Works on desktop and
on phones.

## First-time setup

You need **Node.js 18 or newer** (check with `node -v`). Get it from https://nodejs.org.

Start the backend first (see `../backend/README.md`), so the API runs on port 8000.
Then, inside this `frontend/` folder:

```bash
npm install      # only the first time, or after package.json changes
npm run dev      # start the website
```

Open http://localhost:5173.

Log in with the demo account **demo@dinewise.app / dinewise123**, or sign up.

### See it on your phone

`npm run dev` also prints a "Network" address, like `http://192.168.1.23:5173`.
Open it on a phone that is on the **same Wi-Fi**. (Windows may ask to allow Node.js
through the firewall: allow it on private networks.)

You can also test the phone layout on your computer: in Chrome press `F12`, then the
phone icon (Toggle device toolbar).

## How it talks to the backend

The website calls `/api/...`. In development, Vite forwards every `/api` request to
`http://127.0.0.1:8000` (see `vite.config.js`). So there are no CORS problems and no URLs
to change. If your backend runs somewhere else, start Vite like this:

```bash
# Mac / Linux
VITE_API_TARGET=http://localhost:9000 npm run dev
# Windows PowerShell
$env:VITE_API_TARGET="http://localhost:9000"; npm run dev
```

## Pages

| URL | Page |
|---|---|
| `/` | Home: search, filters, review highlights, restaurant cards (the Figma page) |
| `/discover` | Store locator: map + list of nearby places |
| `/restaurant/:id` | Restaurant details, save, compare, reviews |
| `/compare?left=..&right=..` | Compare two places |
| `/collection` | Saved places (needs login) |
| `/review` | Newest reviews from everyone |
| `/login` | Log in / sign up |

## Folder structure

```
src/
  main.jsx            starts React, router and the shared state
  App.jsx             header, pages (routes), footer
  api.js              every call to the backend
  context/            shared state: login (AuthContext), compare picks (CompareContext)
  components/         small parts: Header, Footer, RestaurantCard, Stars, MapView, ...
  pages/              one file per page
  styles/global.css   all styles; colors are CSS variables at the top
```

## Tips

- To change a color everywhere, edit the variables at the top of `src/styles/global.css`.
- The login token is kept in the browser's localStorage. "Log out" removes it.
- `npm run build` makes a production build in `dist/`.
