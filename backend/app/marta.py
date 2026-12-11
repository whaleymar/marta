"""Client for MARTA's realtime rail arrivals feed.

The feed returns one row per (train, upcoming station).  We group the rows back
into trains and attach a map position for each.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

import httpx

from .geometry import Geometry

API_URL = (
    "https://developerservices.itsmarta.com/mcsmrail/itsmarta/railrealtimearrivals"
    "/developerservices/traindata"
)

# "T348S" -> 348 seconds behind schedule; negative means running early.
_DELAY_RE = re.compile(r"^T(-?\d+)S$")

# Which compass letter each line's geometry runs towards, used to point a train
# that is sitting at a terminal with nowhere further to report.
_FORWARD_DIRECTION = {"RED": "N", "GOLD": "N", "BLUE": "E", "GREEN": "E"}


def load_api_key(env_path: Path | None = None) -> str:
    """Read MARTA_API_KEY from the environment, falling back to ./.env."""
    key = os.environ.get("MARTA_API_KEY")
    if key:
        return key
    env_path = env_path or Path(__file__).resolve().parent.parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, _, value = line.partition("=" if "=" in line else " ")
            if name.strip() == "MARTA_API_KEY":
                return value.strip()
    raise RuntimeError(
        "No MARTA API key found. Set MARTA_API_KEY, or put 'MARTA_API_KEY <key>' in .env"
    )


def _parse_delay(raw: str | None) -> int | None:
    if not raw:
        return None
    m = _DELAY_RE.match(raw.strip())
    return int(m.group(1)) if m else None


def _parse_event_time(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%m/%d/%Y %I:%M:%S %p").isoformat()
    except ValueError:
        return None


def group_trains(rows: list[dict], geometry: Geometry) -> list[dict]:
    """Turn the flat arrival rows into one record per train, positioned on the map."""
    by_train: dict[str, list[dict]] = {}
    for row in rows:
        # Rows without a train id are scheduled departures for trains that have
        # not been dispatched yet -- they carry no position, so we drop them.
        if row.get("TRAIN_ID") and row.get("LATITUDE") and row.get("LONGITUDE"):
            by_train.setdefault(row["TRAIN_ID"], []).append(row)

    trains = []
    for train_id, group in by_train.items():
        group.sort(key=lambda r: int(r["WAITING_SECONDS"]))
        head = group[0]
        line = head["LINE"]
        lat, lon = float(head["LATITUDE"]), float(head["LONGITUDE"])
        fix = geometry.locate(line, lat, lon)
        if fix is None:
            continue

        stops = [
            {
                "station": r["STATION"],
                "eta_seconds": int(r["WAITING_SECONDS"]),
                "eta_text": r["WAITING_TIME"],
                "arrival_time": r["NEXT_ARR"],
            }
            for r in group
        ]
        station = geometry.station(line, head["STATION"])
        next_stop = dict(stops[0])
        next_stop["distance_m"] = round(abs(station["s"] - fix.s)) if station else None

        # Which way along the line the train is travelling: compare where it is
        # with the furthest stop it still reports.  A train waiting at a
        # terminal reports nothing beyond itself, so fall back to its direction.
        last = geometry.station(line, group[-1]["STATION"])
        if last and abs(last["s"] - fix.s) > 1.0:
            forward = last["s"] > fix.s
        else:
            forward = head["DIRECTION"] == _FORWARD_DIRECTION.get(line)

        delay = _parse_delay(head.get("DELAY"))
        trains.append({
            "id": train_id,
            "line": line,
            "direction": head["DIRECTION"],
            "destination": head["DESTINATION"],
            "lat": lat,
            "lon": lon,
            "x": round(fix.x, 2),
            "y": round(fix.y, 2),
            "off_track_m": round(fix.off_track_m, 1),
            # heading along the drawn line, in map degrees (0 = right, 90 = down)
            "heading": round(geometry.bearing(line, fix.s, forward) or 0.0, 1),
            "is_realtime": head.get("IS_REALTIME") == "true",
            "event_time": _parse_event_time(head.get("EVENT_TIME")),
            "delay_seconds": delay,
            "next_stop": next_stop,
            "upcoming": stops[1:],
        })

    trains.sort(key=lambda t: (t["line"], t["id"]))
    return trains


async def fetch_rows(client: httpx.AsyncClient, api_key: str) -> list[dict]:
    resp = await client.get(API_URL, params={"apiKey": api_key}, timeout=15.0)
    resp.raise_for_status()
    return resp.json()
