"""Build the flood-prone street asset register for Cairo and Alexandria from open data only.

One row per ~250 m street unit, with the physical proxies that make a street flood-prone:

  elevation            Copernicus DEM GLO-30 (30 m), sampled at the unit's centroid
  slope                rise over the unit's own length, in percent
  depression           mean elevation in a ~1 km window minus the unit's elevation (metres);
                       positive means the street sits below its surroundings
  drain_distance_m     nearest OSM waterway=drain|ditch vertex (Alexandria has a mapped storm
                       drain network; Cairo mostly does not - reported, not hidden)
  water_distance_m     nearest natural=water / canal / stream / river vertex
  urban_landuse_share  share of eight points on a 150 m ring that fall inside a residential,
                       commercial, industrial, retail or construction landuse polygon
                       (imperviousness proxy)
  population_1km       WorldPop 2020 1 km population for the cell containing the centroid

Nothing here is a model. It is a register of places, each field labelled with its source.
"""
from __future__ import annotations
import json, math, os, sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FLOOD = Path(os.environ.get("ROADGUARD_FLOOD_DIR", ROOT.parent / "flood"))
OUT = ROOT / "data" / "flood_assets.json"

UNIT_M = 250.0
MAX_UNITS_PER_CITY = 4000
SEED = 20261230

CITIES = {
    "alexandria": {"streets": FLOOD / "osm" / "alex_streets.json",
                   "hydro": FLOOD / "osm" / "alex_hydro.json",
                   "dem": [FLOOD / "dem" / "N31_00_E029_00.tif", FLOOD / "dem" / "N31_00_E030_00.tif"]},
    "cairo": {"streets": FLOOD / "osm" / "cairo_streets.json",
              "hydro": FLOOD / "osm" / "cairo_hydro.json",
              "dem": [FLOOD / "dem" / "N30_00_E031_00.tif"]},
}


def hav(a, b):
    """Metres between two lon/lat points."""
    lon1, lat1 = a; lon2, lat2 = b
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return 6371000 * math.hypot(x, y)


def split_way(geom, unit_m=UNIT_M):
    """Split a way's geometry into units of about unit_m metres."""
    pts = [(p["lon"], p["lat"]) for p in geom]
    out, cur, acc = [], [pts[0]], 0.0
    for a, b in zip(pts, pts[1:]):
        d = hav(a, b)
        acc += d
        cur.append(b)
        if acc >= unit_m:
            out.append(cur); cur = [b]; acc = 0.0
    if len(cur) > 1:
        out.append(cur)
    return out


class DEM:
    def __init__(self, paths):
        import rasterio
        self.tiles = []
        for p in paths:
            ds = rasterio.open(p)
            self.tiles.append((ds.bounds, ds.read(1).astype("float32"), ds.nodata))
            ds.close()

    def at(self, lon, lat):
        for b, arr, nodata in self.tiles:
            if b.left <= lon < b.right and b.bottom <= lat < b.top:
                col = int((lon - b.left) / (b.right - b.left) * arr.shape[1])
                row = int((b.top - lat) / (b.top - b.bottom) * arr.shape[0])
                v = arr[min(max(row, 0), arr.shape[0] - 1), min(max(col, 0), arr.shape[1] - 1)]
                if nodata is not None and v == nodata:
                    return None
                return float(v)
        return None


def build_grid(points, cell=0.005):
    """Bucket points into a coarse grid for nearest-neighbour lookups."""
    g = defaultdict(list)
    for p in points:
        g[(int(p[0] // cell), int(p[1] // cell))].append(p)
    return g, cell


def nearest(grid, lon, lat):
    g, cell = grid
    cx, cy = int(lon // cell), int(lat // cell)
    best = None
    for r in range(1, 12):
        for ix in range(cx - r, cx + r + 1):
            for iy in range(cy - r, cy + r + 1):
                for p in g.get((ix, iy), ()):
                    d = hav((lon, lat), p)
                    if best is None or d < best:
                        best = d
        if best is not None and best < r * cell * 111000 * 0.7:
            break
    return best


def load_landuse(path):
    doc = json.loads(Path(path).read_text())
    polys = []
    for e in doc.get("elements", []):
        t = e.get("tags", {})
        if e.get("type") != "way" or t.get("landuse") not in (
                "residential", "commercial", "industrial", "retail", "construction"):
            continue
        geom = e.get("geometry") or []
        if len(geom) < 4:
            continue
        ring = [(p["lon"], p["lat"]) for p in geom]
        xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
        polys.append((min(xs), min(ys), max(xs), max(ys), ring))
    return polys


def in_poly(lon, lat, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-15) + xi):
            inside = not inside
        j = i
    return inside


def urban_share(lon, lat, polys):
    hits = 0
    n = 8
    for k in range(n):
        ang = 2 * math.pi * k / n
        px = lon + 150 * math.cos(ang) / (111320 * math.cos(math.radians(lat)))
        py = lat + 150 * math.sin(ang) / 110540
        for x0, y0, x1, y1, ring in polys:
            if x0 <= px <= x1 and y0 <= py <= y1 and in_poly(px, py, ring):
                hits += 1
                break
    return hits / n


def main():
    rng = np.random.default_rng(SEED)
    pop = {}
    pop_path = FLOOD / "pop" / "ppp_EGY_2020_1km_Aggregated.csv"
    if pop_path.exists():
        for line in pop_path.read_text().splitlines()[1:]:
            parts = line.split(",")
            if len(parts) < 3:
                continue
            try:
                lon, lat, v = float(parts[0]), float(parts[1]), float(parts[2])
            except ValueError:
                continue
            pop[(round(lon, 2), round(lat, 2))] = v

    assets = []
    stats = {}
    for city, cfg in CITIES.items():
        streets = json.loads(Path(cfg["streets"]).read_text())["elements"]
        hydro = json.loads(Path(cfg["hydro"]).read_text())["elements"]
        dem = DEM(cfg["dem"])

        drain_pts, water_pts = [], []
        for e in hydro:
            t = e.get("tags", {})
            geom = e.get("geometry") or []
            pts = [(p["lon"], p["lat"]) for p in geom]
            if not pts:
                continue
            if t.get("waterway") in ("drain", "ditch"):
                drain_pts.extend(pts)
            elif t.get("waterway") in ("canal", "stream", "river") or t.get("natural") == "water":
                water_pts.extend(pts)
        dgrid = build_grid(drain_pts)
        wgrid = build_grid(water_pts)
        polys = load_landuse(cfg["hydro"])

        # candidate units from named streets
        units = []
        for e in streets:
            t = e.get("tags", {})
            name = t.get("name")
            geom = e.get("geometry") or []
            if not name or len(geom) < 2:
                continue
            for seg in split_way(geom):
                if len(seg) < 2:
                    continue
                length = sum(hav(a, b) for a, b in zip(seg, seg[1:]))
                if length < 40:
                    continue
                units.append({"name": name, "highway": t.get("highway"),
                              "geometry": seg, "length_m": round(length, 1)})
        if len(units) > MAX_UNITS_PER_CITY:
            idx = rng.choice(len(units), MAX_UNITS_PER_CITY, replace=False)
            units = [units[i] for i in sorted(idx)]

        kept = 0
        for u in units:
            seg = u["geometry"]
            mid = seg[len(seg) // 2]
            lon, lat = mid
            elev = dem.at(lon, lat)
            if elev is None:
                continue
            samples = [dem.at(p[0], p[1]) for p in seg[::max(1, len(seg) // 6)]]
            samples = [s for s in samples if s is not None] or [elev]
            around = [dem.at(lon + dx, lat + dy)
                      for dx in (-0.005, 0, 0.005) for dy in (-0.005, 0, 0.005)]
            around = [s for s in around if s is not None]
            assets.append({
                "asset_id": f"FL-{city[:2].upper()}-{len(assets)+1:05d}",
                "city": city,
                "name": u["name"],
                "highway": u["highway"],
                "length_m": u["length_m"],
                "lon": round(lon, 6), "lat": round(lat, 6),
                "elevation_m": round(elev, 1),
                "slope_pct": round((max(samples) - min(samples)) / max(u["length_m"], 1) * 100, 2),
                "depression_m": round((sum(around) / len(around)) - elev, 2) if around else None,
                "drain_distance_m": (round(d) if (d := nearest(dgrid, lon, lat)) is not None else None),
                "water_distance_m": (round(d) if (d := nearest(wgrid, lon, lat)) is not None else None),
                "urban_landuse_share": round(urban_share(lon, lat, polys), 2),
                "population_1km": round(pop.get((round(round(lon * 100) / 100, 2),
                                                 round(round(lat * 100) / 100, 2)), 0.0), 1) if pop else None,
                "provenance": {
                    "elevation_m": "Copernicus DEM GLO-30 (real)",
                    "slope_pct": "Copernicus DEM GLO-30 (real)",
                    "depression_m": "Copernicus DEM GLO-30 (real, derived)",
                    "drain_distance_m": "OSM waterway=drain|ditch (real where mapped)",
                    "water_distance_m": "OSM natural=water / waterway (real)",
                    "urban_landuse_share": "OSM landuse (real, proxy for imperviousness)",
                    "population_1km": "WorldPop 2020 1 km (real)",
                    "name": "OSM street name (real)",
                },
            })
            kept += 1
        stats[city] = {"candidate_units": len(units), "kept": kept,
                       "drain_vertices": len(drain_pts), "water_vertices": len(water_pts),
                       "landuse_polygons": len(polys),
                       "streets_named": sum(1 for e in streets if e.get("tags", {}).get("name"))}

    OUT.write_text(json.dumps({"unit_m": UNIT_M, "cities": stats, "assets": assets}, indent=1))
    print(json.dumps(stats, indent=1))
    print("assets:", len(assets))
    arr = {k: [a[k] for a in assets if a[k] is not None] for k in
           ("elevation_m", "slope_pct", "depression_m", "drain_distance_m",
            "water_distance_m", "urban_landuse_share", "population_1km")}
    for k, v in arr.items():
        if v:
            print(f"  {k:<22} n={len(v):>5}  median {np.median(v):>8.2f}  p10 {np.percentile(v,10):>8.2f}  p90 {np.percentile(v,90):>8.2f}")


if __name__ == "__main__":
    main()
