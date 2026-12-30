"""Tag the 60 located accidents by cause, count them, and see which causes kill."""
from __future__ import annotations

import csv, json, re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def cause(note: str) -> str:
    n = (note or "").lower()
    if "derail" in n:
        return "derailment"
    if "fire" in n or "caught fire" in n:
        return "fire"
    if "rear-end" in n or "collided" in n or "collision between two" in n:
        return "train collision"
    if "crossing" in n:
        return "crossing collision"
    if "struck" in n or "hit" in n:
        return "road vehicle or person struck"
    if "buffer" in n or "end of track" in n or "platform" in n:
        return "collision with buffer or platform"
    return "other"


def deaths(note: str) -> int:
    m = re.search(r"(\d+)\s*killed", note or "")
    return int(m.group(1)) if m else 0


def main():
    rows = list(csv.DictReader((ROOT / "data/rail_accidents_geocoded.csv").open()))
    for r in rows:
        r["cause"] = cause(r["note"])
        r["deaths"] = deaths(r["note"])
    with (ROOT / "data/rail_accidents_causes.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    counts = Counter(r["cause"] for r in rows)
    dead = defaultdict(int)
    for r in rows:
        dead[r["cause"]] += r["deaths"]
    total_dead = sum(dead.values())
    out = {"n": len(rows), "counts": dict(counts), "deaths_by_cause": dict(dead),
           "total_stated_deaths": total_dead}
    (REPORTS / "rail_causes.json").write_text(json.dumps(out, indent=1))

    L = ["# What the 60 accidents were, and what killed", "",
         "| Cause | Accidents | Stated deaths |", "|---|---|---|"]
    for c, n in counts.most_common():
        L.append(f"| {c} | {n} | {dead[c]} |")
    L += ["", f"Stated deaths across the set: {total_dead}.", "",
          "Causes are tagged from the report text, not from an official classification; "
          "where a report gives both a crossing and a vehicle, it is tagged as a crossing "
          "collision.", ""]
    (REPORTS / "rail_causes.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
