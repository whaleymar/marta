"""Place a train's GPS fix on the schematic map.

``data/geometry.json`` (built by ``tools/build_geometry.py``) holds, for each
line, a dense list of samples evenly spaced along the real track.  Each sample
carries both the real coordinate and the matching point on the drawn map, so
locating a train is just: find the nearest sample segment, then interpolate.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

GEOMETRY_PATH = Path(__file__).resolve().parent.parent / "data" / "geometry.json"

LAT0 = 33.78
M_PER_DEG_LAT = 110540.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))


@dataclass(frozen=True)
class Fix:
    x: float           # map pixel
    y: float           # map pixel
    s: float           # metres along the line, from its first station
    off_track_m: float  # how far the GPS fix was from the track


class Geometry:
    def __init__(self, path: Path = GEOMETRY_PATH) -> None:
        raw = json.loads(path.read_text())
        self.map = raw["map"]
        self.lines = raw["lines"]
        # pre-project the samples into metres so locate() is a tight loop
        self._projected = {
            name: [
                (lon * M_PER_DEG_LON, lat * M_PER_DEG_LAT, x, y)
                for lat, lon, x, y in line["samples"]
            ]
            for name, line in self.lines.items()
        }
        self._step = {
            name: line["length_m"] / (len(line["samples"]) - 1)
            for name, line in self.lines.items()
        }

    def line_names(self) -> list[str]:
        return list(self.lines)

    def station(self, line: str, name: str) -> dict | None:
        for st in self.lines.get(line, {}).get("stations", []):
            if st["name"] == name:
                return st
        return None

    def bearing(self, line: str, s: float, forward: bool) -> float | None:
        """Direction the drawn line runs at arc length ``s``, in map degrees.

        Measured over a window of samples rather than one step, so a flat spot
        in the drawn path can't produce a wild angle.  ``forward`` is travel in
        the direction of increasing ``s``; 0 deg points right, 90 deg down.
        """
        pts = self._projected.get(line)
        if not pts:
            return None
        window = 4
        i = max(0, min(len(pts) - 1, round(s / self._step[line])))
        a = pts[max(0, i - window)]
        b = pts[min(len(pts) - 1, i + window)]
        dx, dy = b[2] - a[2], b[3] - a[3]
        if dx == 0 and dy == 0:
            return None
        angle = math.degrees(math.atan2(dy, dx))
        return angle if forward else (angle + 180) % 360

    def locate(self, line: str, lat: float, lon: float) -> Fix | None:
        """Snap a GPS fix onto the given line."""
        pts = self._projected.get(line)
        if not pts:
            return None
        px, py = lon * M_PER_DEG_LON, lat * M_PER_DEG_LAT
        best = None
        for i in range(len(pts) - 1):
            ax, ay, aX, aY = pts[i]
            bx, by, bX, bY = pts[i + 1]
            dx, dy = bx - ax, by - ay
            seg = dx * dx + dy * dy
            t = 0.0 if seg == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg))
            cx, cy = ax + t * dx, ay + t * dy
            d = math.hypot(px - cx, py - cy)
            if best is None or d < best[0]:
                best = (d, i, t, aX + t * (bX - aX), aY + t * (bY - aY))
        d, i, t, x, y = best
        return Fix(x=x, y=y, s=(i + t) * self._step[line], off_track_m=d)
