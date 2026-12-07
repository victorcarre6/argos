"""Stratified draw of TNR feeds and the plan estimator.

Usage: python draw.py <full corpus> <full-metrics json> <seed> <output directory>
Writes the drawn feeds as feeds/<unit>.xml.gz, their manifest and the catalog.
Plan (docs/wiki/procedures/tests-and-non-regression.md): 40 feeds, cells of 3 feeds or fewer taken
whole, the rest allocated by largest remainder with at least 1 feed per cell.
Within each stratum, the path cell (feeds with a recent item carrying an exclude
keyword of the frozen filter profile) is taken whole and the rest is drawn.
"""

import gzip
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

SIZE = 40
TAKE_ALL_MAX = 3
CLASSES = ("important", "major", "minor", "patch", "prerelease", "unknown")


def allocation(rows: list[dict]) -> dict[str, int]:
    """Number of feeds to draw in each stratum."""

    sizes = Counter(row["stratum"] for row in rows)
    take_all = {s: n for s, n in sizes.items() if n <= TAKE_ALL_MAX}
    rest = {s: n for s, n in sizes.items() if n > TAKE_ALL_MAX}

    # plus forts restes, au moins 1 flux par cellule
    left = SIZE - sum(take_all.values())
    quota = {s: left * n / sum(rest.values()) for s, n in rest.items()}
    counts = {s: max(1, math.floor(q)) for s, q in quota.items()}
    by_remainder = sorted(rest, key=lambda s: (-(quota[s] - math.floor(quota[s])), s))
    for stratum in by_remainder[: left - sum(counts.values())]:
        counts[stratum] += 1

    return {**counts, **take_all}


def cell(row: dict) -> str:
    """Sampling cell: the stratum, or its path cell taken whole."""

    return row["stratum"] + ("|chemin" if row["exclude_hits"] else "")


def draw(rows: list[dict], seed: int) -> list[str]:
    """Unit ids drawn with the plan, reproducible from the seed."""

    rng = random.Random(seed)
    units = defaultdict(list)
    for row in sorted(rows, key=lambda row: row["unit"]):
        units[cell(row)].append(row["unit"])

    # cellule chemin entière, reste de la strate tiré
    drawn = []
    for stratum, count in sorted(allocation(rows).items()):
        path = units.get(stratum + "|chemin", [])
        rest = units.get(stratum, [])
        drawn.extend(path)
        drawn.extend(rng.sample(rest, min(len(rest), max(1, count - len(path)))))

    return sorted(drawn)


def estimate(rows: list[dict], drawn: list[str]) -> dict[str, float]:
    """Plan estimator: stratified ratios weighted by N_h / n_h."""

    sizes = Counter(cell(row) for row in rows)
    chosen = [row for row in rows if row["unit"] in set(drawn)]
    taken = Counter(cell(row) for row in chosen)

    # totaux pondérés, puis ratios sur les items
    total = Counter()
    for row in chosen:
        weight = sizes[cell(row)] / taken[cell(row)]
        total["feeds"] += weight
        for key in ("items", "tags", "score_sum", "accepted"):
            total[key] += weight * row[key]
        for name in CLASSES:
            total[name] += weight * row["release"][name]
    classified = sum(total[name] for name in CLASSES)

    metrics = {
        "items_per_feed": total["items"] / total["feeds"],
        "tags_per_item": total["tags"] / total["items"],
        "score_mean": total["score_sum"] / total["items"],
        "acceptance": total["accepted"] / total["items"],
    }
    for name in CLASSES:
        metrics[f"release_{name}"] = total[name] / classified if classified else 0.0

    return metrics


def write_sample(corpus: Path, drawn: list[str], seed: int, output: Path) -> None:
    """Copy the drawn feeds gzip-compressed, with their manifest and the catalog."""

    manifest = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    units = [unit for unit in manifest["units"] if unit["unit"] in set(drawn)]

    # octets bruts compressés de façon reproductible (mtime=0)
    (output / "feeds").mkdir(parents=True, exist_ok=True)
    for unit in units:
        content = (corpus / unit["file"]).read_bytes()
        unit["file"] = f"feeds/{unit['unit']}.xml.gz"
        (output / unit["file"]).write_bytes(gzip.compress(content, 9, mtime=0))

    sample = {"captured_at": manifest["captured_at"], "seed": seed, "units": units}
    (output / "manifest.json").write_text(
        json.dumps(sample, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (output / "catalog.json").write_bytes((corpus / "catalog.json").read_bytes())


if __name__ == "__main__":
    corpus, seed, output = Path(sys.argv[1]), int(sys.argv[3]), Path(sys.argv[4])
    full = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    drawn = draw(full, seed)
    write_sample(corpus, drawn, seed, output)
    log_content = f"{len(drawn)} flux tirés (graine {seed}) : {' '.join(drawn)}"
    print(log_content)
