# MARTA Interactive Map

A live map of every train on Atlanta's MARTA rail network. It works by polling MARTA's Realtime Arrivals RESTful API and drawing the train locations on an interactive transit map.

Click a train for its next stops, delay and position. Or click a station for an arrivals board.

**Live version: [cameronwhaley.dev/marta](https://cameronwhaley.dev/marta)**

![The full map with a selected station's arrivals shown](misc/marta-vis-main.png)

![A single train's details](misc/marta-vis-train.png)

## Running it yourself

You need a MARTA API key from [their developer page](https://itsmarta.com/app-developer-resources.aspx).

### Docker

```bash
cp deploy/.env.example deploy/.env   # then fill in MARTA_API_KEY
docker network create web            # only needed once
docker compose -f deploy/docker-compose.yml up --build
```

The app serves the API and the built frontend from one port (8000 by default).
`MARTA_BASE_PATH` decides where it mounts itself (e.g. `/marta`) and is read at runtime, so changing it needs only a restart.

### From source

Put `MARTA_API_KEY=<key>` in a `.env` at the repo root, then:

```bash
cd backend && uv run uvicorn app.main:app     # API on :8000
cd frontend && npm install && npm run dev     # UI on :5173, proxies /api
```

## How it works

`tools/build_geometry.py` lines up MARTA's GTFS track shapes with an SVG rail map, station by station, and writes a dense table of (lat, lon, x, y) samples to `backend/data/geometry.json`. At runtime the server only has to snap each train to the nearest sample. One background task polls MARTA and every browser reads that same cached snapshot, so client count never affects how often the upstream API is hit, and polling pauses entirely when nobody is watching.

## AI disclosure

This was vibe coded over a weekend. The code is probably bad.
