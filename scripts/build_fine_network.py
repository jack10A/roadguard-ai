"""Split the road network into ~500 m units by arc length, inheriting every attribute."""
from __future__ import annotations
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = 0.5


def km(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def point_at(g, cum, d):
    if d <= 0:
        return list(g[0])
    if d >= cum[-1]:
        return list(g[-1])
    for i in range(len(cum) - 1):
        if cum[i + 1] >= d:
            t = (d - cum[i]) / max(cum[i + 1] - cum[i], 1e-12)
            return [g[i][0] + t * (g[i + 1][0] - g[i][0]), g[i][1] + t * (g[i + 1][1] - g[i][1])]
    return list(g[-1])


def main():
    net = json.loads((ROOT / "data/network_national.json").read_text())
    out = []
    for s in net["segments"]:
        g = s["geometry"]
        cum = [0.0]
        for i in range(len(g) - 1):
            cum.append(cum[-1] + km(g[i], g[i + 1]))
        total = cum[-1]
        if total <= 0:
            continue
        n = max(1, round(total / TARGET))
        cuts = [total * k / n for k in range(n + 1)]
        for k in range(n):
            a, b = cuts[k], cuts[k + 1]
            pts = [point_at(g, cum, a)]
            for i, c in enumerate(cum):
                if a < c < b:
                    pts.append(list(g[i]))
            pts.append(point_at(g, cum, b))
            new = dict(s)
            new["segment_id"] = f"{s['segment_id']}-{k+1:02d}"
            new["parent_id"] = s["segment_id"]
            new["geometry"] = pts
            new["length_km"] = round(b - a, 4)
            new["km_start"] = round(s.get("km_start", 0.0) + a, 3)
            new["km_end"] = round(s.get("km_start", 0.0) + b, 3)
            new["lat"], new["lon"] = pts[len(pts) // 2]
            out.append(new)
    fine = dict(net)
    fine["segments"] = out
    (ROOT / "data/network_fine.json").write_text(json.dumps(fine))
    L = sum(x["length_km"] for x in out)
    print("fine segments", len(out), "km", round(L, 1), "median", sorted(x["length_km"] for x in out)[len(out)//2])


if __name__ == "__main__":
    main()
