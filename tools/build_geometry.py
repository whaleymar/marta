"""Precompute the geo -> map-pixel mapping used to place trains on the MARTA map.

Two independent geometries describe the same rail network:

  * MARTA's GTFS feed  -> real track shapes (lat/lon) and real station coordinates
  * the Wikipedia SVG  -> the drawn line for each route, in map pixels

Both pass through the same stations in the same order, so we can anchor them to
each other at every station and interpolate proportionally in between.  The
output is a dense table of (lat, lon, x, y) samples per line; at runtime the
server only has to snap a train's GPS fix to the nearest sample.

Run:  uv run tools/build_geometry.py
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "tools" / "cache"
OUT_JSON = ROOT / "backend" / "data" / "geometry.json"
OUT_SVG = ROOT / "frontend" / "public" / "marta_map.svg"

GTFS_URL = "https://www.itsmarta.com/google_transit_feed/google_transit.zip"
MAP_URL = "https://upload.wikimedia.org/wikipedia/commons/6/6f/MARTA_Rail_Map.svg"

SVG_NS = "{http://www.w3.org/2000/svg}"

# Route ids in the GTFS feed.
GTFS_ROUTES = {"29226": "BLUE", "29227": "GOLD", "29228": "GREEN", "29229": "RED"}

# The <path> in the SVG that draws each route.
SVG_LINE_PATHS = {
    "RED": "path2831",
    "GOLD": "path1936",
    "BLUE": "path3722",
    "GREEN": "path4609",
}

LINE_COLORS = {"RED": "#cc0000", "GOLD": "#f67705", "BLUE": "#0274ba", "GREEN": "#009544"}

# Station names as the realtime API spells them -> the GTFS stop name.
API_TO_GTFS = {
    "AIRPORT STATION": "AIRPORT STATION",
    "ARTS CENTER STATION": "ARTS CENTER STATION",
    "ASHBY STATION": "ASHBY STATION",
    "AVONDALE STATION": "AVONDALE STATION",
    "BANKHEAD STATION": "BANKHEAD STATION",
    "BROOKHAVEN STATION": "BROOKHAVEN-OGLETHORPE STATION",
    "BUCKHEAD STATION": "BUCKHEAD STATION",
    "CHAMBLEE STATION": "CHAMBLEE STATION",
    "CIVIC CENTER STATION": "CIVIC CENTER STATION",
    "COLLEGE PARK STATION": "COLLEGE PARK STATION",
    "DECATUR STATION": "DECATUR STATION",
    "DORAVILLE STATION": "DORAVILLE STATION",
    "DUNWOODY STATION": "DUNWOODY STATION",
    "EAST LAKE STATION": "EAST LAKE STATION",
    "EAST POINT STATION": "EAST POINT STATION",
    "EDGEWOOD CANDLER PARK STATION": "EDGEWOOD-CANDLER PARK STATION",
    "FIVE POINTS STATION": "FIVE POINTS STATION",
    "GARNETT STATION": "GARNETT STATION",
    "GEORGIA STATE STATION": "GEORGIA STATE STATION",
    "HAMILTON E HOLMES STATION": "HAMILTON E HOLMES STATION",
    "INDIAN CREEK STATION": "INDIAN CREEK STATION",
    "INMAN PARK STATION": "INMAN PARK-REYNOLDSTOWN STATION",
    "KENSINGTON STATION": "KENSINGTON STATION",
    "KING MEMORIAL STATION": "KING MEMORIAL STATION",
    "LAKEWOOD STATION": "LAKEWOOD-FT MCPHERSON STATION",
    "LENOX STATION": "LENOX STATION",
    "LINDBERGH STATION": "LINDBERGH CENTER STATION",
    "MEDICAL CENTER STATION": "MEDICAL CENTER STATION",
    "MIDTOWN STATION": "MIDTOWN STATION",
    "NORTH AVE STATION": "NORTH AVENUE STATION",
    "NORTH SPRINGS STATION": "NORTH SPRINGS STATION",
    "OAKLAND CITY STATION": "OAKLAND CITY STATION",
    "OMNI DOME STATION": "SEC DISTRICT STATION",
    "PEACHTREE CENTER STATION": "PEACHTREE CENTER STATION",
    "SANDY SPRINGS STATION": "SANDY SPRINGS STATION",
    "VINE CITY STATION": "VINE CITY STATION",
    "WEST END STATION": "WEST END STATION",
    "WEST LAKE STATION": "WEST LAKE STATION",
}

# Every station marker in the SVG is the same little circle repeated with a
# different transform, so the only stable handle is the element id.  These were
# read off the rendered map.  We take their positions and then strip them, since
# the frontend draws its own clickable dots.
SVG_STATION_CIRCLES = {
    "NORTH SPRINGS STATION": "path11740",
    "SANDY SPRINGS STATION": "path11738",
    "DUNWOODY STATION": "path11736",
    "MEDICAL CENTER STATION": "path11734",
    "DORAVILLE STATION": "path10845",
    "CHAMBLEE STATION": "path10843",
    "BROOKHAVEN STATION": "path10841",
    "BUCKHEAD STATION": "path11732",
    "LENOX STATION": "path10839",
    "LINDBERGH STATION": "path10837",
    "ARTS CENTER STATION": "path10835",
    "MIDTOWN STATION": "path10833",
    "AVONDALE STATION": "path13536",
    "DECATUR STATION": "path13534",
    "KENSINGTON STATION": "path13538",
    "BANKHEAD STATION": "path13518",
    "NORTH AVE STATION": "path10831",
    "INDIAN CREEK STATION": "path13540",
    "CIVIC CENTER STATION": "path10829",
    "EAST LAKE STATION": "path13532",
    "EDGEWOOD CANDLER PARK STATION": "path13530",
    "PEACHTREE CENTER STATION": "path10827",
    "INMAN PARK STATION": "path13528",
    "VINE CITY STATION": "path13520",
    "ASHBY STATION": "path13516",
    "OMNI DOME STATION": "path13522",
    "HAMILTON E HOLMES STATION": "path13512",
    "FIVE POINTS STATION": "path10825",
    "WEST LAKE STATION": "path13514",
    "GEORGIA STATE STATION": "path13524",
    "KING MEMORIAL STATION": "path13526",
    "GARNETT STATION": "path10823",
    "WEST END STATION": "path10821",
    "OAKLAND CITY STATION": "path10819",
    "LAKEWOOD STATION": "path10817",
    "EAST POINT STATION": "path10815",
    "COLLEGE PARK STATION": "path10813",
    "AIRPORT STATION": "path8156",
}

# Station labels are drawn by the frontend, not baked into the map, so they can
# keep a constant size while you zoom.  Each entry is
# (display name, dx, dy, text-anchor); the offsets are screen pixels from the
# station dot.
STATION_LABELS = {
    # north / red
    "NORTH SPRINGS STATION": ("North Springs", -14, 4, "end"),
    "SANDY SPRINGS STATION": ("Sandy Springs", 14, 4, "start"),
    "DUNWOODY STATION": ("Dunwoody", 14, 4, "start"),
    "MEDICAL CENTER STATION": ("Medical Center", 14, 4, "start"),
    "BUCKHEAD STATION": ("Buckhead", -14, 4, "end"),
    "LINDBERGH STATION": ("Lindbergh Center", -14, 4, "end"),
    # northeast / gold
    "DORAVILLE STATION": ("Doraville", 14, 4, "start"),
    "CHAMBLEE STATION": ("Chamblee", 14, 4, "start"),
    "BROOKHAVEN STATION": ("Brookhaven", 14, 4, "start"),
    "LENOX STATION": ("Lenox", 14, 4, "start"),
    # midtown trunk
    "ARTS CENTER STATION": ("Arts Center", 14, 4, "start"),
    "MIDTOWN STATION": ("Midtown", 14, 4, "start"),
    "NORTH AVE STATION": ("North Avenue", 14, 4, "start"),
    "CIVIC CENTER STATION": ("Civic Center", 14, 4, "start"),
    "PEACHTREE CENTER STATION": ("Peachtree Center", 14, 4, "start"),
    # downtown knot
    "FIVE POINTS STATION": ("Five Points", 0, 34, "middle"),
    "OMNI DOME STATION": ("Dome/GWCC", 0, -16, "middle"),
    "VINE CITY STATION": ("Vine City", 0, 22, "middle"),
    "GARNETT STATION": ("Garnett", -14, 14, "end"),
    "GEORGIA STATE STATION": ("Georgia State", 0, 34, "middle"),
    "KING MEMORIAL STATION": ("King Memorial", -10, -18, "end"),
    # west / blue
    "HAMILTON E HOLMES STATION": ("H.E. Holmes", 0, -16, "middle"),
    "WEST LAKE STATION": ("West Lake", 0, -16, "middle"),
    "ASHBY STATION": ("Ashby", 0, 22, "middle"),
    "BANKHEAD STATION": ("Bankhead", -14, 4, "end"),
    # east / blue
    "INMAN PARK STATION": ("Inman Park", 0, 22, "middle"),
    "EDGEWOOD CANDLER PARK STATION": ("Edgewood/Candler Park", 30, -16, "middle"),
    "EAST LAKE STATION": ("East Lake", 0, 22, "middle"),
    "DECATUR STATION": ("Decatur", 0, -16, "middle"),
    "AVONDALE STATION": ("Avondale", 0, -16, "middle"),
    "KENSINGTON STATION": ("Kensington", 0, -16, "middle"),
    "INDIAN CREEK STATION": ("Indian Creek", 0, 22, "middle"),
    # south / red + gold
    "WEST END STATION": ("West End", 14, 4, "start"),
    "OAKLAND CITY STATION": ("Oakland City", -14, 4, "end"),
    "LAKEWOOD STATION": ("Lakewood/Ft. McPherson", 14, 4, "start"),
    "EAST POINT STATION": ("East Point", -14, 4, "end"),
    "COLLEGE PARK STATION": ("College Park", -14, 4, "end"),
    "AIRPORT STATION": ("Airport", 14, 4, "start"),
}

# The two thin leaders that pointed from a label to its station dot; they go
# with the text.
SVG_LEADER_PATHS = {"path26030", "path27112"}

SAMPLES_PER_LINE = 600
LAT0 = 33.78  # reference latitude for the local equirectangular projection


# --------------------------------------------------------------------------- #
# small geometry helpers -- everything works on flat (x, y) polylines
# --------------------------------------------------------------------------- #

def to_meters(lat: float, lon: float) -> tuple[float, float]:
    return (lon * 111320.0 * math.cos(math.radians(LAT0)), lat * 110540.0)


def cumulative(points: list[tuple[float, float]]) -> list[float]:
    out = [0.0]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        out.append(out[-1] + math.hypot(x1 - x0, y1 - y0))
    return out


def project(points: list[tuple[float, float]], cum: list[float], px: float, py: float):
    """Nearest point on the polyline: returns (distance, arc_length)."""
    best = (float("inf"), 0.0)
    for i, ((x0, y0), (x1, y1)) in enumerate(zip(points, points[1:])):
        dx, dy = x1 - x0, y1 - y0
        seg = dx * dx + dy * dy
        t = 0.0 if seg == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / seg))
        cx, cy = x0 + t * dx, y0 + t * dy
        d = math.hypot(px - cx, py - cy)
        if d < best[0]:
            best = (d, cum[i] + t * math.sqrt(seg))
    return best


def point_at(points: list[tuple[float, float]], cum: list[float], s: float):
    s = max(cum[0], min(cum[-1], s))
    lo, hi = 0, len(cum) - 1
    while lo < hi - 1:
        mid = (lo + hi) // 2
        if cum[mid] <= s:
            lo = mid
        else:
            hi = mid
    span = cum[hi] - cum[lo]
    t = 0.0 if span == 0 else (s - cum[lo]) / span
    (x0, y0), (x1, y1) = points[lo], points[hi]
    return (x0 + t * (x1 - x0), y0 + t * (y1 - y0))


def piecewise(anchors: list[tuple[float, float]], value: float) -> float:
    """Map a value through a monotonic (from, to) anchor table, extrapolating
    the end segments so trains just past a terminal still land sensibly."""
    if value <= anchors[0][0]:
        (a0, b0), (a1, b1) = anchors[0], anchors[1]
    elif value >= anchors[-1][0]:
        (a0, b0), (a1, b1) = anchors[-2], anchors[-1]
    else:
        i = max(i for i, (a, _) in enumerate(anchors) if a <= value)
        (a0, b0), (a1, b1) = anchors[i], anchors[i + 1]
    if a1 == a0:
        return b0
    return b0 + (value - a0) * (b1 - b0) / (a1 - a0)


# --------------------------------------------------------------------------- #
# SVG parsing
# --------------------------------------------------------------------------- #

def parse_transform(spec: str | None):
    if not spec:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    spec = spec.strip()
    m = re.match(r"^matrix\(([^)]*)\)$", spec)
    if m:
        return tuple(float(v) for v in re.split(r"[,\s]+", m.group(1).strip()))
    m = re.match(r"^translate\(([^)]*)\)$", spec)
    if m:
        vals = [float(v) for v in re.split(r"[,\s]+", m.group(1).strip())]
        if len(vals) == 1:
            vals.append(0.0)
        return (1.0, 0.0, 0.0, 1.0, vals[0], vals[1])
    return None  # only used for markers in <defs>, which we skip


def flatten_path(d: str, steps: int = 40) -> list[tuple[float, float]]:
    """Flatten an SVG path made of M/L/C commands into a polyline."""
    tokens = re.findall(r"[MmLlCcZz]|-?\d*\.?\d+(?:e-?\d+)?", d)
    pts: list[tuple[float, float]] = []
    i = 0
    cmd = None
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    while i < len(tokens):
        if tokens[i] in "MmLlCcZz":
            cmd = tokens[i]
            i += 1
            continue
        rel = cmd.islower()
        if cmd in "Mm":
            x, y = float(tokens[i]), float(tokens[i + 1])
            i += 2
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            start = cur
            pts.append(cur)
            cmd = "l" if rel else "L"
        elif cmd in "Ll":
            x, y = float(tokens[i]), float(tokens[i + 1])
            i += 2
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            pts.append(cur)
        elif cmd in "Cc":
            nums = [float(v) for v in tokens[i:i + 6]]
            i += 6
            if rel:
                c1 = (cur[0] + nums[0], cur[1] + nums[1])
                c2 = (cur[0] + nums[2], cur[1] + nums[3])
                end = (cur[0] + nums[4], cur[1] + nums[5])
            else:
                c1, c2, end = (nums[0], nums[1]), (nums[2], nums[3]), (nums[4], nums[5])
            p0 = cur
            for k in range(1, steps + 1):
                t = k / steps
                u = 1 - t
                pts.append((
                    u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * end[0],
                    u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * end[1],
                ))
            cur = end
        elif cmd in "Zz":
            pts.append(start)
            cur = start
        else:
            raise ValueError(f"unsupported path command {cmd!r}")
    return pts


def read_svg(path: Path):
    """Return (paths_by_id, station_circle_centers, map size)."""
    root = ET.parse(path).getroot()
    paths: dict[str, str] = {}
    circles: dict[str, tuple[float, float]] = {}

    def walk(node, tf):
        if node.tag in (SVG_NS + "defs", SVG_NS + "metadata"):
            return
        local = parse_transform(node.get("transform"))
        if local is None:
            return
        a, b, c, d, e, f = tf
        A, B, C, D, E, F = local
        comp = (a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D,
                a * E + c * F + e, b * E + d * F + f)
        if node.tag == SVG_NS + "path":
            pid, dd = node.get("id"), node.get("d", "")
            if pid in SVG_LINE_PATHS.values():
                paths[pid] = dd
            elif len(dd) < 140 and " A " in dd:
                # station marker: an arc pair whose endpoints straddle the centre
                nums = [float(v) for v in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", dd)]
                cx, cy = (nums[0] + nums[7]) / 2, (nums[1] + nums[8]) / 2
                circles[pid] = (comp[0] * cx + comp[2] * cy + comp[4],
                                comp[1] * cx + comp[3] * cy + comp[5])
        for child in node:
            walk(child, comp)

    walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    size = (float(root.get("width")), float(root.get("height")))
    return paths, circles, size


# --------------------------------------------------------------------------- #
# GTFS
# --------------------------------------------------------------------------- #

def read_gtfs(path: Path):
    """Longest direction-0 pattern per rail line: its stop list and track shape."""
    zf = zipfile.ZipFile(path)

    def rows(name):
        return csv.DictReader(io.TextIOWrapper(zf.open(name), "utf-8-sig"))

    trips = [t for t in rows("trips.txt") if t["route_id"] in GTFS_ROUTES]
    wanted_trips = {t["trip_id"] for t in trips}
    stop_seq = defaultdict(list)
    for r in rows("stop_times.txt"):
        if r["trip_id"] in wanted_trips:
            stop_seq[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"]))

    stops = {s["stop_id"]: s for s in rows("stops.txt")}
    wanted_shapes = {t["shape_id"] for t in trips}
    shapes = defaultdict(list)
    for r in rows("shapes.txt"):
        if r["shape_id"] in wanted_shapes:
            shapes[r["shape_id"]].append(
                (int(r["shape_pt_sequence"]), float(r["shape_pt_lat"]), float(r["shape_pt_lon"]))
            )

    out = {}
    for line in ("RED", "GOLD", "BLUE", "GREEN"):
        candidates = [t for t in trips
                      if GTFS_ROUTES[t["route_id"]] == line and t["direction_id"] == "0"]
        trip = max(candidates, key=lambda t: len(stop_seq.get(t["trip_id"], [])))
        out[line] = {
            "stops": [
                {
                    "gtfs_name": stops[sid]["stop_name"],
                    "lat": float(stops[sid]["stop_lat"]),
                    "lon": float(stops[sid]["stop_lon"]),
                }
                for _, sid in sorted(stop_seq[trip["trip_id"]])
            ],
            "shape": [(la, lo) for _, la, lo in sorted(shapes[trip["shape_id"]])],
        }
    return out


def strip_static_art(svg_path: Path, dest: Path) -> None:
    """Write a copy of the map with the text and station dots removed.

    Both scale with the map, which makes the text illegible when zoomed out and
    leaves the dots unclickable; the frontend draws its own at a constant size.
    Everything textual lives in paths whose id starts with "text", plus two
    leader lines and the arrowhead marker they use.
    """
    for prefix, uri in (
        ("", "http://www.w3.org/2000/svg"),
        ("inkscape", "http://www.inkscape.org/namespaces/inkscape"),
        ("sodipodi", "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"),
        ("dc", "http://purl.org/dc/elements/1.1/"),
        ("cc", "http://web.resource.org/cc/"),
        ("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#"),
    ):
        ET.register_namespace(prefix, uri)

    tree = ET.parse(svg_path)
    removed = 0
    for parent in tree.getroot().iter():
        for child in list(parent):
            pid = child.get("id") or ""
            drawn_by_frontend = (
                pid.startswith("text")
                or pid in SVG_LEADER_PATHS
                or pid in set(SVG_STATION_CIRCLES.values())
            )
            if (child.tag == SVG_NS + "path" and drawn_by_frontend) \
                    or child.tag == SVG_NS + "defs":
                parent.remove(child)
                removed += 1
    tree.write(dest, xml_declaration=True, encoding="utf-8")
    print(f"  stripped {removed} text/station elements from the map")


def download(url: str, dest: Path) -> Path:
    if dest.exists():
        print(f"  using cached {dest.name}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "marta-vis/0.1"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        dest.write_bytes(resp.read())
    return dest


def main() -> None:
    print("fetching sources")
    gtfs_zip = download(GTFS_URL, CACHE / "google_transit.zip")
    svg_file = download(MAP_URL, CACHE / "MARTA_Rail_Map.svg")

    print("reading svg")
    svg_paths, circles, (width, height) = read_svg(svg_file)
    gtfs_to_api = {v: k for k, v in API_TO_GTFS.items()}

    print("reading gtfs")
    gtfs = read_gtfs(gtfs_zip)

    lines = {}
    for line, info in gtfs.items():
        # --- pixel side: the drawn route, flattened
        px_pts = flatten_path(svg_paths[SVG_LINE_PATHS[line]])
        px_cum = cumulative(px_pts)

        # --- geo side: the real track shape, in metres
        geo_pts = [to_meters(la, lo) for la, lo in info["shape"]]
        geo_cum = cumulative(geo_pts)

        stations, anchors = [], []
        for stop in info["stops"]:
            api_name = gtfs_to_api[stop["gtfs_name"]]
            marker = circles[SVG_STATION_CIRCLES[api_name]]
            mx, my = to_meters(stop["lat"], stop["lon"])
            geo_off, s_geo = project(geo_pts, geo_cum, mx, my)
            px_off, s_px = project(px_pts, px_cum, *marker)
            anchors.append((s_geo, s_px))
            display, dx, dy, anchor = STATION_LABELS[api_name]
            stations.append({
                "name": api_name,
                "label": display,
                "label_dx": dx,
                "label_dy": dy,
                "label_anchor": anchor,
                "lat": stop["lat"],
                "lon": stop["lon"],
                "x": round(marker[0], 2),
                "y": round(marker[1], 2),
                # metres along the line from its first station's end of the track
                "s": round(s_geo, 1),
            })
            if geo_off > 120:
                print(f"  !! {line} {api_name}: {geo_off:.0f} m off its track shape")

        # The SVG draws some lines end-to-start relative to the GTFS direction.
        if anchors[-1][1] < anchors[0][1]:
            total = px_cum[-1]
            anchors = [(g, total - p) for g, p in anchors]
            px_pts = px_pts[::-1]
            px_cum = cumulative(px_pts)
        assert all(a[0] < b[0] for a, b in zip(anchors, anchors[1:])), f"{line}: geo anchors"
        assert all(a[1] < b[1] for a, b in zip(anchors, anchors[1:])), f"{line}: pixel anchors"

        # --- resample: evenly along the real track, paired with map pixels
        samples = []
        for k in range(SAMPLES_PER_LINE + 1):
            s_geo = geo_cum[-1] * k / SAMPLES_PER_LINE
            x, y = point_at(px_pts, px_cum, piecewise(anchors, s_geo))
            samples.append([s_geo, round(x, 2), round(y, 2)])

        # latitude/longitude for each sample, straight off the shape
        latlon_pts = [(lo, la) for la, lo in info["shape"]]  # (x=lon, y=lat) for lerp
        for s in samples:
            lon, lat = point_at(latlon_pts, geo_cum, s[0])
            s[0] = round(lat, 6)
            s.insert(1, round(lon, 6))

        lines[line] = {
            "color": LINE_COLORS[line],
            "length_m": round(geo_cum[-1], 1),
            "stations": stations,
            # [lat, lon, x, y] evenly spaced along the real track
            "samples": samples,
        }
        print(f"  {line}: {len(stations)} stations, "
              f"{geo_cum[-1] / 1000:.1f} km track -> {px_cum[-1]:.0f} px")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({
        "map": {"width": width, "height": height},
        "lines": lines,
    }))
    print(f"wrote {OUT_JSON.relative_to(ROOT)}")

    OUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    strip_static_art(svg_file, OUT_SVG)
    print(f"wrote {OUT_SVG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
