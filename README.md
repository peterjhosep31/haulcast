# Haulcast

Weather-aware truck routing. Given an origin, a destination, a departure time and
a load weight, Haulcast compares three routes, forecasts the weather at each
checkpoint for the time the truck will reach it, and recommends the safest one.

> Work in progress: the project structure is in place; features are being built.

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
        ├── services.py      # runs a trip request end to end
        ├── serializers.py
        ├── views.py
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
.venv/bin/python manage.py runserver 8020
```

**Client** (in a second terminal)

```bash
cd client
npm install
npm run dev
```

Open http://localhost:5180, enter a trip and press **Plan trip**. The form starts filled in with Cheyenne, WY to Salt Lake City, UT (a route across I-80, where wind is common).

The first time the map is opened the base map tiles take a few seconds to load; the three routes appear when the plan returns (usually 3 to 8 seconds).

## Environment variables

**Server** (`server/.env`)

| Variable | Default | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | dev-only key | Required in production |
| `DJANGO_DEBUG` | `true` | Set to `false` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5180` | Comma-separated client origins |
| `TOMTOM_API_KEY` | empty | **Required.** TomTom key for geocoding and truck routing ([free account](https://developer.tomtom.com)) |
| `TOMTOM_BASE_URL` | `https://api.tomtom.com` | |
| `OPEN_METEO_BASE_URL` | `https://api.open-meteo.com/v1` | Open-Meteo needs no key |
| `PLAN_RATE_LIMIT` | `20/min` | Trip plans allowed per client IP |

**Client** (`client/.env.local`)

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | empty | Leave empty in development (Vite forwards `/api` to `http://127.0.0.1:8020`); set to the API origin in production |

## Tests

```bash
cd server && .venv/bin/python manage.py test   # domain, providers, service and API
cd client && npm test                           # formats, route comparison, truck position, heatmap data
```

## The map and the forecast slider

The weather is requested **once**, with the trip: the response carries a risk index (0 to 1) for each weather cell along the corridor, for each of the next 48 hours. Moving the slider does not call the server.

- **Dots** are the checkpoints: the risk at the time the truck is expected to reach each one.
- **The shaded area** is the corridor at the time on the slider. It has the same colours as the dots. Hour 0 is the current hour, and the slider starts at the departure hour when that is within the 48 hours.
- **The truck** shows where the selected route's truck will be at the slider's time, placed on the road from the checkpoints' ETAs. **Play** runs through the 48 hours in about 10 seconds.
- The shaded area is made of blurred circles, one per cell, each coloured by its own risk. It does not use MapLibre's `heatmap` layer, which adds up nearby points: there the colour depends on how many cells are close together, so a corridor that is uniformly High could be drawn as No Travel where routes meet.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/health/` | Returns `{"status": "ok"}` |
| POST | `/api/trips/plan/` | Plans a trip: 3 routes, checkpoints with ETA, weather and risk, the recommendation and a 0–48 h heatmap |

### `POST /api/trips/plan/`

```json
{
  "origin": "Dallas, TX",
  "destination": "Denver, CO",
  "departure": "2026-12-11T14:00:00Z",
  "load_lb": 40000,
  "interval_mi": 25
}
```

- `departure` must include a time zone, be no more than 5 minutes in the past and at most 7 days ahead.
- `load_lb` is the weight of the load, 1 to 80,000 lb. Routing uses the gross weight (load + 35,000 lb for a standard tractor-trailer, 70 ft by 8.5 ft by 13.5 ft); the response flags `overweight` when that passes the 80,000 lb legal limit (a load above 45,000 lb) but still plans the trip. The risk rules use the load alone. `interval_mi` is 10, 25 or 50.

The response has `routes` (geometry as GeoJSON `[lon, lat]`, a risk summary and every checkpoint with its ETA, weather and level), `recommendation` (`route_id`, `criterion` and a readable `reason`) and `heatmap` (cells every ~10 miles along the corridor, each with 49 hourly risk-index values from 0 to 1, where `floor(index × 4)` is the risk level). Risk levels are integers 0–4, named in `risk_levels`. Step timings are in the `Server-Timing` header.

Errors always look like `{"error": {"code", "message", "field"?, "fields"?}}`:

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | A field is missing or invalid (`fields` lists them) |
| 422 | `place_not_found` | Origin or destination cannot be found (`field` says which) |
| 422 | `same_place` | Origin and destination are the same place |
| 422 | `no_route` | No truck route between the places |
| 429 | `rate_limited` | More than 20 plans per minute from one client |
| 502 | `provider_unavailable` | TomTom or Open-Meteo failed |
