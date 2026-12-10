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

Open http://localhost:5180. The page shows `API: ok` when it can reach the server.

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

**Client** (`client/.env.local`)

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | empty | Leave empty in development (Vite forwards `/api` to `http://127.0.0.1:8020`); set to the API origin in production |

## Tests

```bash
cd server
.venv/bin/python manage.py test
```

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/health/` | Returns `{"status": "ok"}` |
