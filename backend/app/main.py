"""Backend for the MARTA train visualizer.

A single background task polls MARTA every POLL_SECONDS and keeps the latest
snapshot in memory; every browser reads that cached snapshot, so the number of
connected clients never changes how often we hit the API.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .geometry import GEOMETRY_PATH, Geometry
from .marta import fetch_rows, group_trains, load_api_key

POLL_SECONDS = 5.0

log = logging.getLogger("marta")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
# httpx logs full request URLs, which would put the API key in the log
logging.getLogger("httpx").setLevel(logging.WARNING)

geometry = Geometry()

snapshot: dict = {"updated_at": None, "trains": [], "error": "starting up"}


async def poll_forever() -> None:
    api_key = load_api_key()
    async with httpx.AsyncClient() as client:
        while True:
            started = asyncio.get_event_loop().time()
            try:
                rows = await fetch_rows(client, api_key)
                snapshot["trains"] = group_trains(rows, geometry)
                snapshot["updated_at"] = datetime.now(timezone.utc).isoformat()
                snapshot["error"] = None
                log.info("%d trains", len(snapshot["trains"]))
            except Exception as exc:  # keep serving the last good snapshot
                snapshot["error"] = f"{type(exc).__name__}: {exc}"
                log.warning("poll failed: %s", snapshot["error"])
            await asyncio.sleep(max(0.0, POLL_SECONDS - (asyncio.get_event_loop().time() - started)))


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(poll_forever())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="MARTA train visualizer", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/trains")
async def trains() -> JSONResponse:
    updated = snapshot["updated_at"]
    age = None
    if updated:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(updated)).total_seconds()
    return JSONResponse({
        "updated_at": updated,
        "age_seconds": round(age, 1) if age is not None else None,
        "poll_seconds": POLL_SECONDS,
        "error": snapshot["error"],
        "trains": snapshot["trains"],
    })


@app.get("/api/geometry")
async def geometry_endpoint() -> JSONResponse:
    """Map size, line colours and station positions, in map-pixel coordinates."""
    raw = json.loads(GEOMETRY_PATH.read_text())
    return JSONResponse({
        "map": raw["map"],
        "lines": {
            name: {"color": line["color"], "stations": line["stations"]}
            for name, line in raw["lines"].items()
        },
    })


# Serve the built frontend when it exists, so `vite build` gives a single origin.
_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
