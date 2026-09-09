"""Backend for the MARTA train visualizer.

A single background task polls MARTA every POLL_SECONDS and keeps the latest
snapshot in memory; every browser reads that cached snapshot, so the number of
connected clients never changes how often we hit the API.

Clients poll over plain HTTP, so "connected" means "asked for data recently":
once nothing has asked for IDLE_AFTER seconds the poller stops calling MARTA
altogether, and the next request wakes it again.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .geometry import GEOMETRY_PATH, Geometry
from .marta import fetch_rows, group_trains, load_api_key

# Where this app is mounted, e.g. "/marta".  Read at runtime, so one image
# serves at any path: the proxy passes requests through untouched, and the
# frontend uses relative URLs, so neither needs rebuilding when this changes.
BASE_PATH = os.environ.get("BASE_PATH", "").rstrip("/")

POLL_SECONDS = 5.0
# A browser polls every POLL_SECONDS, so this tolerates a couple of missed
# rounds (a throttled background tab, a slow network) before we call it idle.
IDLE_AFTER = POLL_SECONDS * 3

log = logging.getLogger("marta")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
# httpx logs full request URLs, which would put the API key in the log
logging.getLogger("httpx").setLevel(logging.WARNING)

geometry = Geometry()

# "version" counts snapshots so a request can tell when a fresh one has landed.
snapshot: dict = {"updated_at": None, "version": 0, "trains": [], "error": "starting up"}

_last_client_seen = 0.0  # monotonic clock
_client_arrived = asyncio.Event()


def note_client() -> None:
    """Record that a client just asked for data, waking the poller if needed."""
    global _last_client_seen
    _last_client_seen = asyncio.get_running_loop().time()
    _client_arrived.set()


def _has_clients() -> bool:
    return asyncio.get_running_loop().time() - _last_client_seen < IDLE_AFTER


async def _wait_for_fresh(timeout: float = 3.0) -> None:
    """Wait briefly for the next snapshot, so the first request after an idle
    spell doesn't hand back trains from however long ago."""
    version = snapshot["version"]
    loop = asyncio.get_running_loop()
    until = loop.time() + timeout
    while snapshot["version"] == version and loop.time() < until:
        await asyncio.sleep(0.05)


async def poll_forever() -> None:
    api_key = load_api_key()
    async with httpx.AsyncClient() as client:
        while True:
            # Nobody is watching: stop calling MARTA until a client comes back.
            # Clearing before the re-check means a request that lands in
            # between still wakes us.
            _client_arrived.clear()
            if not _has_clients():
                log.info("no clients for %.0fs, pausing polling", IDLE_AFTER)
                await _client_arrived.wait()
                log.info("client returned, resuming polling")

            started = asyncio.get_running_loop().time()
            try:
                rows = await fetch_rows(client, api_key)
                snapshot["trains"] = group_trains(rows, geometry)
                snapshot["updated_at"] = datetime.now(timezone.utc).isoformat()
                snapshot["error"] = None
                log.info("%d trains", len(snapshot["trains"]))
            except Exception as exc:  # keep serving the last good snapshot
                snapshot["error"] = f"{type(exc).__name__}: {exc}"
                log.warning("poll failed: %s", snapshot["error"])
            snapshot["version"] += 1
            await asyncio.sleep(max(0.0, POLL_SECONDS - (asyncio.get_running_loop().time() - started)))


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


router = APIRouter()


@router.get("/api/trains")
async def trains() -> JSONResponse:
    was_idle = not _has_clients()
    note_client()
    if was_idle:
        await _wait_for_fresh()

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


@router.get("/api/geometry")
async def geometry_endpoint() -> JSONResponse:
    """Map size, line colours and station positions, in map-pixel coordinates."""
    note_client()  # a page is loading, so trains will be wanted in a moment
    raw = json.loads(GEOMETRY_PATH.read_text())
    return JSONResponse({
        "map": raw["map"],
        "lines": {
            name: {"color": line["color"], "stations": line["stations"]}
            for name, line in raw["lines"].items()
        },
    })


# Routes go on before the static mount below, which would otherwise swallow
# everything under BASE_PATH.
app.include_router(router, prefix=BASE_PATH)

# Serve the built frontend when it exists, so `vite build` gives a single origin.
_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount(BASE_PATH or "/", StaticFiles(directory=_dist, html=True), name="frontend")
