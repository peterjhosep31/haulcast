# Haulcast

Weather-aware truck routing. Given an origin, a destination, a departure time and
a load weight, Haulcast compares three routes, forecasts the weather at each
checkpoint for the time the truck will reach it, and recommends the safest one.

**Live app:** https://haulcast-nu.vercel.app (the API sleeps when idle: the first request after a quiet period can take about a minute).

## Stack

| Part | Technology |
|---|---|
| Client | React, TypeScript, Vite |
| Server | Django, Django REST Framework |
| Routing | TomTom truck routing and geocoding |
| Weather | Open-Meteo hourly forecast |

## Project structure

```text
haulcast/
├── client/                  # React app
│   └── src/
│       ├── api/             # calls to the Django API
│       ├── components/      # form, route summaries, forecast slider
│       ├── map/             # routes, checkpoints and heatmap layers
│       ├── hooks/
│       └── types/
└── server/                  # Django API
    ├── config/              # settings and root URLs
    └── trips/
        ├── domain/          # pure logic: risk, checkpoints, recommendation
        ├── providers/       # routing, geocoding and weather API clients
        ├── services.py      # TripPlanner: runs a trip request end to end
        ├── serializers.py   # request validation and response shapes
        ├── views.py         # one class per endpoint, one error handler
        └── tests/
```

`trips/domain/` has no Django imports and no network calls, so the risk and
recommendation rules can be tested on their own.

## Run locally

Requirements: Python 3.12+ and Node.js 20+.

**Server**

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp env.example .env        # then put your TomTom key in .env (TOMTOM_API_KEY=...)
.venv/bin/python manage.py runserver 8020
```

`env.example` already sets `DJANGO_DEBUG=true`, which local development needs: without it the server starts as production and asks for a `DJANGO_SECRET_KEY`. The TomTom key is free ([developer.tomtom.com](https://developer.tomtom.com)); without it no trip can be planned.

**Client** (in a second terminal)

```bash
cd client
npm install
npm run dev
```

Open http://localhost:5180, enter a trip and press **Plan trip**. The form starts filled in with Cheyenne, WY to Salt Lake City, UT (a route across I-80, where wind is common).

The first time the map is opened the base map tiles take a few seconds to load; the three routes appear when the plan returns (usually 3 to 8 seconds).

## Deploy

- **API on Render:** a Blueprint (`render.yaml`) describes the web service: `gunicorn` with one process and 8 threads (the caches and the rate limit live in memory, so one process keeps them whole), a generated `DJANGO_SECRET_KEY`, `TRUSTED_PROXY_COUNT=1` and Render's own host name allowed automatically. In the dashboard set `TOMTOM_API_KEY` and `CORS_ALLOWED_ORIGINS` (the client's origin).
- **Client on Vercel:** root directory `client`, framework Vite, and the variable `VITE_API_URL` set to the API's origin. `client/vercel.json` adds the security headers and a CSP that allows the API on `*.onrender.com`.
- **Free tier:** Render puts an idle service to sleep and waking it takes about a minute. The page asks `/api/health/` when it opens and says so while it waits; an external pinger (cron-job.org, every 10 minutes) keeps it awake.
- **Weather through a small proxy:** Open-Meteo limits its free API per IP address (10,000 calls a day), and Render's addresses are shared with many other apps, so on Render the limit is often already used up (the API then answers `503 weather_limit`). The fix is to send the weather requests through a Cloudflare Worker, which has its own quota. Create a Worker, paste the code below with `SECRET` replaced by a long random string, and set `OPEN_METEO_BASE_URL` on Render to `https://<worker>.workers.dev/<SECRET>/v1`. The secret in the path keeps the Worker from being used as an open proxy, and it only forwards `GET /v1/forecast`.

```js
export default {
  async fetch(request) {
    const url = new URL(request.url)
    const [, secret, version, endpoint, ...rest] = url.pathname.split('/')
    if (request.method !== 'GET' || secret !== 'SECRET' || version !== 'v1' || endpoint !== 'forecast' || rest.length)
      return new Response('Not found', { status: 404 })
    const target = new URL('https://api.open-meteo.com/v1/forecast')
    target.search = url.search
    const answer = await fetch(target, { cf: { cacheTtl: 600, cacheEverything: true } })
    return new Response(answer.body, {
      status: answer.status,
      headers: { 'content-type': answer.headers.get('content-type') || 'application/json' },
    })
  },
}
```

## Environment variables

**Server** (`server/.env`, start from `server/env.example`)

| Variable | Default | Description |
|---|---|---|
| `DJANGO_DEBUG` | `false` | Set `true` for local development only. With it unset the server runs as production |
| `DJANGO_SECRET_KEY` | empty | **Required unless `DJANGO_DEBUG=true`**: the server refuses to start without it |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5180` | Comma-separated client origins; only these may read the API from a browser |
| `TRUSTED_PROXY_COUNT` | `0` | How many proxies sit in front of the server (Render: `1`). Needed for the rate limit to see the real client address; see Security |
| `SECURE_SSL_REDIRECT` | `true` (off in debug) | Redirect HTTP to HTTPS; the proxy's `X-Forwarded-Proto` is trusted |
| `TOMTOM_API_KEY` | empty | **Required.** TomTom key for geocoding and truck routing ([free account](https://developer.tomtom.com)) |
| `TOMTOM_BASE_URL` | `https://api.tomtom.com` | |
| `OPEN_METEO_BASE_URL` | `https://api.open-meteo.com/v1` | Open-Meteo needs no key. On a shared host, point it at a proxy (see Deploy) |
| `PLAN_RATE_LIMIT` | `20/min` | Trip plans allowed per client IP |
| `PREVIEW_RATE_LIMIT` | `40/min` | First-route previews allowed per client IP |
| `HEATMAP_RATE_LIMIT` | `60/min` | Heatmap chunks allowed per client IP |
| `SUGGEST_RATE_LIMIT` | `120/min` | City suggestions allowed per client IP |
| `REVERSE_RATE_LIMIT` | `60/min` | Map points named per client IP |

**Client** (`client/.env.local`)

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | empty | Leave empty in development (Vite forwards `/api` to `http://127.0.0.1:8020`); set to the API origin in production |

## Security

The API is public and keeps no accounts or data, so what it protects is its providers' quota
(TomTom and Open-Meteo), the TomTom key, and the people using the client.

| Concern | What is done |
|---|---|
| **Rate limiting** | Each endpoint has its own limit per client IP (see the `*_RATE_LIMIT` variables); over it, the answer is `429` with `Retry-After`. The client address is the one the host's proxy saw: with `TRUSTED_PROXY_COUNT=0` the `X-Forwarded-For` header is ignored, so writing a new address in it on every request buys nothing. Counters live in each process's memory: with several server processes the limit is per process. |
| **Input** | Every field is validated before use: length, type, range, a time zone on dates, finite numbers only. Points must be in North America, so a request cannot spend quota on the other side of the world. A body over 32 KB is refused unread. |
| **Injection** | No database and no SQL. User text goes to the providers as one encoded URL segment (tested with `../`, `?key=` and line breaks); it is never put in a command, a file path or HTML. The client renders text through React and never sets `innerHTML`. |
| **CORS** | Only the origins in `CORS_ALLOWED_ORIGINS`; only `GET`, `POST` and the `content-type` header; no credentials; only under `/api/`. |
| **Headers** | The API answers `Content-Security-Policy: default-src 'none'`, `X-Frame-Options: DENY`, `nosniff` and `Referrer-Policy: no-referrer`. The client is served with a CSP, HSTS, `Permissions-Policy` and the same framing and sniffing protections (`client/vercel.json`; `vite preview` uses the same file). |
| **HTTPS** | In production the server redirects to HTTPS, trusts only the proxy's protocol header and sends HSTS. |
| **Secrets** | The TomTom key lives in the environment, never in the repository (`.env` is ignored) and never in an error message or a log: provider errors never include the URL, and the HTTP client's request logging is switched off because TomTom takes the key as a query parameter. |
| **Safe defaults** | With nothing configured the server runs as production: debug off, and it will not start without `DJANGO_SECRET_KEY`. |
| **Dependencies** | `npm audit` reports no known vulnerabilities; Python packages are pinned in `requirements.txt`. |

`CSRF` protection is not enabled on purpose: the API has no cookies, sessions or authentication,
so there is no logged-in browser for a forged request to use.

## Tests

```bash
cd server && .venv/bin/python manage.py test   # domain, providers, service and API
cd client && npm test                           # formats, route comparison, truck position, heatmap data
```

## The map and the forecast slider

A trip arrives in three steps, so the screen fills in instead of waiting for everything:

1. **Preview** (about 2 s): the provider's best route is drawn as soon as it is known.
2. **Plan** (about 5 s): the three routes, their checkpoints, risk and the recommendation.
3. **Heatmap** (about 1 s more): a risk index (0 to 1) for each weather cell along the corridor, for each of the next 48 hours, in chunks of up to 60 cells, the recommended route's first. The slider works from the moment the plan arrives; the colours fill in as the chunks do. Moving the slider never calls the server.

A free server sleeps when idle. The page asks `/api/health/` as soon as it opens, shows "Waking up the server" while it takes long to answer (about a minute), and sends the trip by itself when it is ready.

- **Dots** are the checkpoints: the risk at the time the truck is expected to reach each one.
- **The shaded area** is the corridor at the time on the slider. It has the same colours as the dots. Hour 0 is the current hour, and the slider starts at the departure hour when that is within the 48 hours.
- **The truck** shows where the selected route's truck will be at the slider's time, placed on the road from the checkpoints' ETAs. **Play** runs through the 48 hours in about 10 seconds.
- **Hovering a route** (the line or a dot) shows the weather under the pointer at the slider's time: wind, rain and snow with their risk levels, read from the nearest heatmap point. Below it, the weather the truck will meet at that stretch when it passes (the checkpoint's own forecast, as in the dots), so the two can be compared.
- **Under the slider**, a strip shows the weather where the truck is at the slider's time, from the heatmap point nearest to the truck. It changes as the slider or Play moves the truck and the hour.
- The shaded area is made of blurred circles, one per cell, each coloured by its own risk. It does not use MapLibre's `heatmap` layer, which adds up nearby points: there the colour depends on how many cells are close together, so a corridor that is uniformly High could be drawn as No Travel where routes meet.

## Picking the trip's ends on the map

Next to each place field there is a pin button, and below them **Choose A and B on the map**. While picking, a banner over the map says which point is wanted, the cursor becomes a crosshair and the next click sets it: A first and then B (or just the one whose pin was pressed). The server names the point after the town it belongs to (TomTom reverse geocoding, at most 25 km away), so the form shows "Erie, CO" rather than coordinates, and the trip starts exactly where the driver clicked. A click at sea or outside the US and Canada is refused with the reason and the same end stays waiting; if the naming service is down the point is used with its coordinates as its name. Esc or Cancel stops picking. Picked places (and cities chosen from the suggestions) are marked A and B on the map.

The crosshair button next to the origin sets it to **where the driver is now**: the browser asks for permission, and the position is named like a map click (so the same rules apply: outside the US and Canada it is refused, and if the naming service is down the coordinates are used). The position is only used to name the origin and is never stored. The page's `Permissions-Policy` allows geolocation for the site itself (`geolocation=(self)`) and nobody else.

## Language and theme

The interface is in English and Spanish, with a button in the header to switch (the choice is remembered; until then it follows the browser's language). The text of the interface is its own key: `t('Plan trip')` in `client/src/i18n/` returns the Spanish from `es.ts`, and a test fails if a text has no translation or a placeholder is lost. The server keeps writing in English; the messages and the recommendation's reason are translated in the client by matching the server's fixed templates (`PATTERNS` in `es.ts`), and any unknown text is shown as it came. Numbers and dates follow the language.

The theme is light or dark. Until the driver chooses one it follows the device (`prefers-color-scheme`) and changes with it; the choice is then kept. The colours are CSS variables (`index.css`), and the dark base map is made by darkening the colours of the OpenFreeMap style when it loads (`lib/mapStyle.ts`), so no second map style is needed.

## Small helpers

- **Now** next to the departure sets it to the current time (the server accepts a departure up to 5 minutes in the past).
- When two routes are nearly the same trip (within 4% of the miles, at least 3, and 5% of the time, at least 5 minutes) a notice says so and by how much, so their almost equal numbers do not look like a mistake.

## How the recommendation is made

Routes that cross a **No Travel** checkpoint are left out. The rest are compared in the order the assessment asks for: fewest **Severe** miles, then fewest **High** miles, then lowest **average risk**, then shortest **travel time**. Severe and High miles are compared exactly. Average risk only separates two routes when they differ by more than 0.05 (on the 0-4 scale): below that they tie on risk and the faster one wins, because 0.09 against 0.10 is a rounding difference that should not send a truck hours out of its way (Seattle to Missoula did exactly that before this margin). The `reason` says which criterion decided, names the route it beat, and says what the choice costs when the recommended route is not the fastest. If every route has a No Travel checkpoint the answer is "do not travel", with no route.

## Legal rest breaks

Arrival times assume the truck never stops, which is wrong on a long trip: a US driver may drive 11 hours and must take a 30-minute break after 8 hours and 10 hours off after 11 (49 CFR 395.3). When a route needs rests the app says so and offers **Add legal rest breaks**; the same trip is then planned again with the rests in every ETA (so the weather at each checkpoint is read at the time the truck really gets there), the rests are marked on the selected route, the truck stands still during them and routes are ranked by their total time. They are off by default because the assessment does not ask for them. Simplifications: the driver leaves rested, and the 14-hour duty window, the 60/70-hour weekly limit, loading and fuel stops are not modelled. The forecast is fetched for the trip *with* its rests either way, so asking for them later finds it in the cache.

## Assumptions

The assessment leaves some things open. These are the choices made:

| # | Open point | What Haulcast does |
|---|---|---|
| 1 | "No Travel" is not in the order of preference. | A route with a No Travel checkpoint is left out; if all three have one, it says not to travel. |
| 2 | A point can have wind, rain and snow at once. | Its level is the worst of the three. |
| 3 | Table limits repeat between levels (0.25 is both Moderate and High). | The limit value goes to the higher level, except rain 1.00 and snow 3.0, which stay Severe because No Travel needs more than that (`>1.00`, `>3.0`). |
| 4 | Wind ranges are whole numbers (25-34, 35-44): where is 34.5? | They are minimums: Moderate from 25, High from 35, Severe from 45, No Travel from 55. |
| 5 | The routing service may return fewer than three routes. | The missing ones are made by routing through a point beside the straight line (see below) and flagged as a **Detour**. |
| 6 | Is hour 0 of the slider now, or the departure? | **Now**; the slider opens at the departure hour when it falls inside the 48 hours, and says so. |
| 7 | How are miles counted per level? | Each stretch between two checkpoints takes the worse level of its two ends, so a hazard is never diluted by a calm neighbour. |
| 8 | "Average risk" is not defined. | Low 0, Moderate 1, High 2, Severe 3, No Travel 4, weighted by miles. |
| 9 | Sustained wind or gusts? | By default the sustained wind at 10 m: the table speaks of wind speed. The gusts are always shown next to it, and the option **Count wind gusts as wind** reads the stronger of the two in the table (and in the load rules) instead. |
| 10 | When is the weather read at a checkpoint? | At the hour nearest to its ETA, with no interpolation. The ETA follows the speed TomTom expects on each stretch. |
| 11 | The weight of the load vs. the weight of the truck. | The risk rules use the load alone. Routing uses the gross weight (load + 35,000 lb tractor-trailer). |

## How the three routes are made

TomTom is asked for the fastest truck route and up to two alternatives. When it offers fewer than three (common on long trips), Haulcast makes the rest by routing through points beside the middle of the **straight line** from origin to destination (15% and 8% of its length, to each side). All four calls go out at once, and the routes kept are the ones that share the least road with the routes already chosen, so the three options are different ways to go, not the same road with a detour. Routes that drive out to a dead end and back, or follow the same road as another, are dropped. Routes made this way are flagged as a **Detour** in the app.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/health/` | Returns `{"status": "ok"}` |
| GET | `/api/places/reverse/?lat=&lon=` | The town or city a point picked on the map belongs to, at that point: `{"label", "lat", "lon"}`. `422 place_not_found` for the sea or a point outside the US and Canada; `400` outside North America |
| GET | `/api/places/suggest/?q=` | Up to 6 US and Canadian cities that start like `q` (2+ characters), each with its coordinates: `{"suggestions": [{"label", "lat", "lon"}]}` |
| POST | `/api/trips/preview/` | The provider's best route only (it becomes route A of the plan) |
| POST | `/api/trips/plan/` | Plans a trip: 3 routes, checkpoints with ETA, weather and risk, the recommendation, and where the heatmap has points |
| POST | `/api/trips/heatmap/` | The 0–48 h risk of up to 60 of those points |

### `POST /api/trips/plan/` (and `/preview/`, which takes the same body)

```json
{
  "origin": "Dallas, TX",
  "destination": "Denver, CO",
  "departure": "2026-12-11T14:00:00Z",
  "load_lb": 40000,
  "interval_mi": 25,
  "include_rests": false
}
```

- `origin_point` and `destination_point` are optional `[lat, lon]` pairs. The web app sends them when the user picks a city from the suggestions, so the server uses that exact place instead of geocoding the text.
- `include_rests` (optional, default `false`) adds the legal rests to every arrival time (see Legal rest breaks).
- `include_gusts` (optional, default `false`) reads the table's wind as the stronger of the wind and its gust (assumption 9). The plan echoes it, and the heatmap request takes it too so the map agrees with the plan.
- `departure` must include a time zone, be no more than 5 minutes in the past and at most 7 days ahead.
- `load_lb` is the weight of the load, 1 to 80,000 lb. Routing uses the gross weight (load + 35,000 lb for a standard tractor-trailer, 70 ft by 8.5 ft by 13.5 ft); the response flags `overweight` when that passes the 80,000 lb legal limit (a load above 45,000 lb) but still plans the trip. The risk rules use the load alone. `interval_mi` is 10, 25 or 50.

The response has `routes` (geometry as GeoJSON `[lon, lat]`, a risk summary and every checkpoint with its ETA, weather and level), `recommendation` (`route_id`, `criterion` and a readable `reason`) and `heatmap` (`start`, `hours`, `spacing_mi` and `cells`: the points `{lat, lon}` every 10–12.5 miles along the corridor, or every 25–50 on long trips, the recommended route's first). Each route also has `driving_s`, `required_rest_s` and `rests` (`{kind, mile, lat, lon, start, end}`, empty unless `include_rests`); `duration_s` and the ETAs include the rests taken. Risk levels are integers 0–4, named in `risk_levels`. Step timings are in the `Server-Timing` header.

### `POST /api/trips/heatmap/`

```json
{ "cells": [[32.8, -96.8], [32.9, -96.9]], "start": "<heatmap.start of the plan>", "load_lb": 40000 }
```

Returns `{start, hours, cells}`. Each cell is `{lat, lon, index, wind_mph, gust_mph, rain_in_hr, snow_in_hr, wind_level, rain_level, snow_level, load_rule}`, and every one of those lists has 49 values, one per hour from `start`: `index` is the risk index from 0 to 1 (`floor(index × 4)` is the risk level) that the colours are drawn from; the others are the weather behind it, the risk level of each condition, and whether the load rules raised the wind level. A value is `null` where there is no forecast. `start` must be the current hour of the plan (at most 3 hours old). A chunk of 60 cells is about 90 KB (9 KB compressed).

**Weather quota.** Open-Meteo counts every cell as one call (600 a minute). So the plan only fetches the checkpoint cells, the heatmap points are chosen on the same cells, forecasts are cached for an hour, and a trip whose checkpoints would need more than 400 cells uses a coarser grid (0.2 or 0.3 degrees). Routes are cached for an hour too: asking again for the same trip does not call TomTom.

Errors always look like `{"error": {"code", "message", "field"?, "fields"?}}`:

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | A field is missing or invalid (`fields` lists them) |
| 422 | `place_not_found` | Origin or destination cannot be found (`field` says which) |
| 422 | `same_place` | Origin and destination are the same place |
| 422 | `no_route` | No truck route between the places |
| 429 | `rate_limited` | Too many requests from one client |
| 502 | `provider_unavailable` | TomTom or Open-Meteo failed or took too long |
| 503 | `weather_limit` | Open-Meteo's request quota is used up; `Retry-After: 60`. The client waits and continues the heatmap by itself |
