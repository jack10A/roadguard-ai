"""Build the simulated world and fit the shipped models.

Writes data/world.json (segments, snapshots, incidents, future window) and
data/trained.json (the models the app loads). Fixed seed, so it reproduces.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import pipeline, sim  # noqa: E402

SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 20261230


def main():
    t0 = time.time()
    world = sim.build_world(SEED)
    (ROOT / "data" / "world.json").write_text(json.dumps(world))
    print(f"world: {len(world['segments'])} segments, {len(world['incidents'])} incidents "
          f"({time.time()-t0:.1f}s)")
    trained = pipeline.train_models(world)
    pipeline.save_trained(trained)
    print(f"models trained and saved ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    main()
