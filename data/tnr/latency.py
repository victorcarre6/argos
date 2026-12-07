"""Latency of the ingestion entry point on the whole TNR sample.

Usage:
  python latency.py
      Median seconds of fetch_source over every feed of the sample, in this
      process, after one warm-up pass. TNR_BACKEND selects the tree.
  python latency.py alternate <departure backend> [rounds]
      Alternates the departure tree and the current tree, one process per
      round (20 rounds by default), prints the medians and the measured noise,
      and writes latence.local.json: the machine-local reference git ignores.
"""

import json
import os
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import metrics

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "latence.local.json"
PASSES = 3


def measure() -> float:
    """Median seconds of one ingestion of the whole sample."""

    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    catalog = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    now = datetime.fromisoformat(manifest["captured_at"])
    feeds = [
        (unit, metrics.read_feed(HERE / unit["file"])) for unit in manifest["units"]
    ]
    profile = catalog["score_profile"]

    # un passage de chauffe, puis la médiane de PASSES passages
    timings = []
    for _ in range(PASSES + 1):
        start = time.perf_counter()
        for unit, content in feeds:
            metrics.ingest(unit, content, catalog[unit["mode"]], profile, now)
        timings.append(time.perf_counter() - start)

    return statistics.median(timings[1:])


def run(backend: Path) -> float:
    """One measurement in a fresh process on the given backend tree."""

    environment = {**os.environ, "TNR_BACKEND": str(backend)}
    output = subprocess.run(
        [sys.executable, str(Path(__file__).resolve())],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    return float(output)


def alternate(departure: Path, rounds: int) -> dict:
    """Alternated control: departure tree, then current tree, for each round."""

    current = metrics.ROOT / "backend"
    series = {"departure": [], "current": []}
    for _ in range(rounds):
        series["departure"].append(run(departure))
        series["current"].append(run(current))

    # bruit : plus grand écart relatif d'un tour à la médiane de son arbre
    medians = {tree: statistics.median(values) for tree, values in series.items()}
    noise = max(
        abs(value - medians[tree]) / medians[tree]
        for tree, values in series.items()
        for value in values
    )

    return {
        "rounds": rounds,
        "departure": str(departure),
        "departure_median": medians["departure"],
        "current_median": medians["current"],
        "difference": medians["current"] / medians["departure"] - 1,
        "noise": noise,
        "tolerance": 2 * noise,
        "series": series,
    }


def main() -> None:
    if sys.argv[1:2] != ["alternate"]:
        print(f"{measure():.6f}")
        return

    rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 20
    result = alternate(Path(sys.argv[2]).resolve(), rounds)
    REFERENCE.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")

    # logging
    log_content = (
        f"départ {result['departure_median']:.4f} s, "
        f"courant {result['current_median']:.4f} s, "
        f"écart {result['difference']:+.1%}, bruit {result['noise']:.1%}, "
        f"tolérance {result['tolerance']:.1%} ({rounds} tours)"
    )
    print(log_content)


if __name__ == "__main__":
    main()
